"""Remembering who has signed in and what they did, and reporting it to admins."""
import csv
import io
import json
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.models.app_extras import AccessGroups, AccessUser, AuditLog

TOUCH_EVERY = 300                    # seconds between "last seen" updates for one person, so reading a page doesn't write to the database
PRUNE_EVERY = 86400
RETAIN_DAYS = 365
WINDOW_DAYS = 7
_last_touch: dict = {}
_last_prune = [0.0]


def _new_session():
    from sqlalchemy.ext.asyncio import async_sessionmaker
    from app.db.session import engine
    return async_sessionmaker(engine, expire_on_commit=False)()


async def record(decision, method: str, path: str, ip: str = None, session_factory=None, clock=time.time) -> None:
    """Keep what's worth keeping about one request: the person's 'last seen', and (for changes and refused requests) a line in the audit log.
    Never raises, and never stores what was in the request: a failure to keep the log must not stop anyone doing their work."""
    ident, now = decision.identity, clock()
    if ident is None:
        return
    signature = (decision.role, tuple(ident.groups))
    last = _last_touch.get(ident.email)
    touch = last is None or now - last[0] >= TOUCH_EVERY or last[1] != signature                    # on a schedule, and straight away when someone's role or groups change
    prune = decision.record and now - _last_prune[0] >= PRUNE_EVERY
    if not (decision.record or touch):
        return
    try:
        async with (session_factory or _new_session)() as db:
            stamp = datetime.fromtimestamp(now, tz=timezone.utc)
            if decision.record:
                db.add(AuditLog(email=ident.email, role=decision.role, method=method.upper()[:8], path=path[:300], allowed=decision.allowed, blocked=decision.block,
                                reason=(decision.reason or None) and decision.reason[:255], ip=(ip or None) and ip[:64]))
            if touch:
                stmt = pg_insert(AccessUser).values(email=ident.email, name=ident.name or None, role=decision.role, first_seen_at=stamp, last_seen_at=stamp)
                await db.execute(stmt.on_conflict_do_update(index_elements=["email"], set_={"name": stmt.excluded.name, "role": stmt.excluded.role, "last_seen_at": stmt.excluded.last_seen_at}))
                seen = pg_insert(AccessGroups).values(email=ident.email, groups=json.dumps(list(ident.groups))[:4000], updated_at=stamp)
                await db.execute(seen.on_conflict_do_update(index_elements=["email"], set_={"groups": seen.excluded.groups, "updated_at": seen.excluded.updated_at}))
            if prune:
                await db.execute(delete(AuditLog).where(AuditLog.at < stamp - timedelta(days=RETAIN_DAYS)))
            await db.commit()
        if touch:
            _last_touch[ident.email] = (now, signature)
        if prune:
            _last_prune[0] = now
    except Exception:
        pass


def _csv(rows, columns) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([label for _, label in columns])
    for row in rows:
        writer.writerow(["" if row.get(key) is None else str(row[key]).lstrip("=+-@") if isinstance(row.get(key), str) and key != "at" else row.get(key) for key, _ in columns])   # no spreadsheet formulas from stored text
    return out.getvalue()


def _iso(dt):
    return dt.isoformat() if dt else None


class AccessService:
    def __init__(self, db):
        self.db = db

    async def overview(self, cfg) -> dict:
        since = datetime.now(timezone.utc) - timedelta(days=WINDOW_DAYS)
        people = (await self.db.execute(select(AccessUser.email, AccessUser.name, AccessUser.role, AccessUser.first_seen_at, AccessUser.last_seen_at).order_by(AccessUser.last_seen_at.desc()).limit(200))).all()
        received = {}
        for email, raw in (await self.db.execute(select(AccessGroups.email, AccessGroups.groups))).all():
            try:
                received[email] = [str(g) for g in json.loads(raw or "[]")]
            except ValueError:
                received[email] = []
        users = [{"email": e, "name": n, "role": r, "first_seen_at": _iso(f), "last_seen_at": _iso(l), "groups": received.get(e)} for e, n, r, f, l in people]      # None = not recorded yet
        blocked = would = changes = 0
        for allowed, was_blocked, n in (await self.db.execute(select(AuditLog.allowed, AuditLog.blocked, func.count()).where(AuditLog.at >= since).group_by(AuditLog.allowed, AuditLog.blocked))).all():
            n = int(n or 0)
            if was_blocked:
                blocked += n
            elif not allowed:
                would += n
            else:
                changes += n
        would_block = [{"email": e, "role": r, "method": m, "path": p, "count": int(c or 0), "last_at": _iso(l)} for e, r, m, p, c, l in (await self.db.execute(
            select(AuditLog.email, AuditLog.role, AuditLog.method, AuditLog.path, func.count(), func.max(AuditLog.at))
            .where(AuditLog.at >= since, AuditLog.allowed == False, AuditLog.blocked == False)          # noqa: E712
            .group_by(AuditLog.email, AuditLog.role, AuditLog.method, AuditLog.path).order_by(func.count().desc()).limit(20))).all()]
        return {"mode": cfg.mode, "effective_mode": cfg.effective_mode, "problem": cfg.problem, "issuer": cfg.issuer, "groups_claim": cfg.groups_claim,
                "admin_groups": list(cfg.admin_groups), "viewer_groups": list(cfg.viewer_groups), "break_glass_count": len(cfg.break_glass),
                "window_days": WINDOW_DAYS, "users": users, "counts": {"blocked": blocked, "would_block": would, "changes": changes}, "would_block": would_block}

    async def audit(self, email: str = None, only_blocked: bool = False, only_changes: bool = False, limit: int = 200) -> list:
        query = select(AuditLog.at, AuditLog.email, AuditLog.role, AuditLog.method, AuditLog.path, AuditLog.allowed, AuditLog.blocked, AuditLog.reason, AuditLog.ip)
        if email and email.strip():
            query = query.where(AuditLog.email.ilike(f"%{email.strip()[:100]}%"))
        if only_blocked:
            query = query.where(AuditLog.allowed == False)                                              # noqa: E712
        if only_changes:
            query = query.where(AuditLog.method != "GET")
        rows = (await self.db.execute(query.order_by(AuditLog.at.desc()).limit(max(1, min(int(limit or 200), 500))))).all()
        return [{"at": _iso(a), "email": e, "role": r, "method": m, "path": p, "allowed": bool(al), "blocked": bool(b), "reason": rs, "ip": ip,
                 "outcome": "Blocked" if b else "Would be blocked" if not al else "Allowed"} for a, e, r, m, p, al, b, rs, ip in rows]

    async def audit_csv(self, **kw) -> str:
        return _csv(await self.audit(**kw), [("at", "When"), ("email", "Person"), ("role", "Role"), ("method", "Method"), ("path", "What"), ("outcome", "Outcome"), ("reason", "Why"), ("ip", "From")])
