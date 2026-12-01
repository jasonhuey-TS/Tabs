"""Why does Zylo count a different number of active people for an app than Tab does?

Tab calls someone active when Okta (or a connected vendor) recorded activity for them in the app's activity window. Zylo calls someone active
using its best usage source for that app, which for some apps is a direct integration with the vendor, not Okta. This lines the two lists
up by email, using the SAME window for both, and says where and why they differ. Read-only: nothing is changed in Tab or in Zylo.
"""
import uuid
from collections import Counter
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from app.models import AppUser, User
from app.models.app_extras import AppSetting, ExternalLink

SOURCE, KIND = "zylo", "application"
DEFAULT_THRESHOLD = 30
LIST_LIMIT = 100
NEEDS_PERMISSION = ("Zylo's token needs one more permission to compare people: team:read. In Zylo, open Admin > Company Tokens, request a token that includes it, "
                    "and save the new token on the Zylo Sync page.")


def pick(row: dict, *names):
    for n in names:
        if row.get(n) not in (None, ""):
            return row[n]
    return None


def parse_when(value):
    """A Zylo date or timestamp as an aware datetime, or None."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=timezone.utc)
    text = str(value).strip().replace("Z", "+00:00")
    try:
        d = datetime.fromisoformat(text)
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _day(d):
    return d.date().isoformat() if d else None


def compare_people(zylo_rows, tab_rows, window: int, now: datetime) -> dict:
    """zylo_rows: Zylo's application users. tab_rows: [(email, name, last_login_at)] for the people assigned in Tab."""
    cut = now - timedelta(days=window)
    active = lambda d: d is not None and d >= cut
    zylo = {}
    for r in zylo_rows:
        email = str(pick(r, "email") or "").strip().lower()
        if not email:
            continue
        last = parse_when(pick(r, "last_activity_date", "last_activity", "last_active_date"))
        kept = zylo.get(email)
        if kept is None or (last is not None and (kept["last"] is None or last > kept["last"])):          # someone listed twice: the later activity is the one that counts
            zylo[email] = {"last": last, "source": str(pick(r, "integration_type") or "").strip(), "flag": pick(r, "active") is True}
    sources = Counter(z["source"] for z in zylo.values() if z["source"])
    flagged = sum(1 for z in zylo.values() if z["flag"])
    tab = {}
    for email, name, last in tab_rows:
        e = str(email or "").strip().lower()
        if e:
            tab[e] = {"name": name or "", "last": parse_when(last)}

    groups = {"both": [], "zylo_only": [], "tab_only": [], "neither": []}
    reasons = {"tab_older": 0, "tab_none": 0, "not_in_tab": 0, "zylo_older": 0, "zylo_none": 0, "not_in_zylo": 0}
    for email in sorted(set(zylo) | set(tab)):
        z, t = zylo.get(email), tab.get(email)
        za, ta = bool(z) and active(z["last"]), bool(t) and active(t["last"])
        entry = {"email": email, "name": (t or {}).get("name") or "", "zylo_last": _day(z["last"]) if z else None, "tab_last": _day(t["last"]) if t else None, "reason": None}
        if za and ta:
            key = "both"
        elif za:
            key, entry["reason"] = "zylo_only", "not_in_tab" if t is None else "tab_none" if t["last"] is None else "tab_older"
        elif ta:
            key, entry["reason"] = "tab_only", "not_in_zylo" if z is None else "zylo_none" if z["last"] is None else "zylo_older"
        else:
            key = "neither"
        if entry["reason"]:
            reasons[entry["reason"]] += 1
        groups[key].append(entry)
    result = {"window_days": window, "tab": {"people": len(tab), "active": sum(1 for t in tab.values() if active(t["last"]))},
              "zylo": {"people": len(zylo), "active": sum(1 for z in zylo.values() if active(z["last"])), "flagged_active": flagged or None},
              "counts": {k: len(v) for k, v in groups.items()}, "reasons": reasons, "sources": [{"name": n, "people": c} for n, c in sources.most_common(4)],
              "lists": {k: v[:LIST_LIMIT] for k, v in groups.items()}, "more": {k: max(0, len(v) - LIST_LIMIT) for k, v in groups.items()}}
    result["explanation"] = explain(result)
    return result


def explain(r: dict) -> list:
    """The answer in plain sentences."""
    c, why, w = r["counts"], r["reasons"], r["window_days"]
    out = []
    if r["sources"]:
        names = ", ".join(s["name"] for s in r["sources"][:3])
        out.append(f"Zylo gets this app's activity from: {names}. Tab only counts sign-ins that Okta records (or a vendor connector you've set up).")
    if c["zylo_only"]:
        parts = []
        if why["tab_none"]:
            parts.append(f"{why['tab_none']} are assigned in Tab but have no sign-in recorded at all")
        if why["tab_older"]:
            parts.append(f"{why['tab_older']} have an older sign-in in Tab")
        if why["not_in_tab"]:
            parts.append(f"{why['not_in_tab']} aren't assigned to this app in Tab")
        out.append(f"{c['zylo_only']} people are active in Zylo but not in Tab within {w} days: " + "; ".join(parts) + ".")
        if why["tab_none"] + why["tab_older"] >= max(1, c["zylo_only"] // 2) and not (len(r["sources"]) == 1 and r["sources"][0]["name"].lower() == "okta"):
            out.append("That usually means they use the app directly rather than signing in through Okta, so only the app itself (or Zylo's integration with it) can see their activity.")
    if c["tab_only"]:
        parts = []
        if why["zylo_older"]:
            parts.append(f"{why['zylo_older']} have older activity in Zylo")
        if why["zylo_none"]:
            parts.append(f"{why['zylo_none']} have no activity date in Zylo")
        if why["not_in_zylo"]:
            parts.append(f"{why['not_in_zylo']} aren't listed for this app in Zylo")
        out.append(f"{c['tab_only']} people are active in Tab but not in Zylo: " + "; ".join(parts) + ".")
    if not c["zylo_only"] and not c["tab_only"]:
        out.append(f"Tab and Zylo agree: the same {c['both']} people are active in the past {w} days." if c["both"] else f"Neither shows anyone active in the past {w} days.")
    return out


class ZyloCompareService:
    def __init__(self, db):
        self.db = db

    async def compare(self, app_id, fetcher=None, cfg_loader=None, now=None) -> dict:
        try:
            app_uuid = uuid.UUID(str(app_id))
        except (ValueError, TypeError):
            return {"state": "error", "message": "That app wasn't found."}
        link = (await self.db.execute(select(ExternalLink.external_id, ExternalLink.label).where(
            ExternalLink.source == SOURCE, ExternalLink.kind == KIND, ExternalLink.status == "matched", ExternalLink.local_id == app_uuid))).first()
        if link is None:
            return {"state": "not_matched", "message": "This app isn't matched to a Zylo app yet. Match it on the Zylo Sync page, then come back."}
        if cfg_loader is None:
            from app.connectors.zylo import load_cfg as cfg_loader
        cfg = await cfg_loader(self.db)
        if not (cfg.get("token_id") and cfg.get("token_secret")):
            return {"state": "not_connected", "message": "Save your Zylo token on the Zylo Sync page first."}
        threshold = (await self.db.execute(select(AppSetting.activity_threshold_days).where(AppSetting.app_id == app_uuid))).scalar_one_or_none() or DEFAULT_THRESHOLD
        try:
            if fetcher is not None:
                zylo_rows = await fetcher(None, cfg, "/v2/applicationUsers", {"application_id": link[0]})
            else:
                import httpx
                from app.connectors.zylo import fetch_all
                async with httpx.AsyncClient(timeout=60) as client:
                    zylo_rows = await fetch_all(client, cfg, "/v2/applicationUsers", {"application_id": link[0]})
        except Exception as exc:
            text = str(exc)
            if "403" in text or "401" in text:
                return {"state": "needs_permission", "message": NEEDS_PERMISSION}
            return {"state": "error", "message": f"Zylo couldn't be reached: {text[:200]}"}
        tab_rows = (await self.db.execute(select(User.email, User.full_name, AppUser.last_login_at).select_from(AppUser).join(User, User.id == AppUser.user_id).where(AppUser.app_id == app_uuid))).all()
        return {"state": "ok", "zylo_app": {"id": link[0], "name": link[1]}, **compare_people(zylo_rows, tab_rows, int(threshold), now or datetime.now(timezone.utc))}
