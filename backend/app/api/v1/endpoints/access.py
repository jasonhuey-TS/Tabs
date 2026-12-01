"""Who am I, who has signed in, and what has been done. The last three are for admins (the access check enforces that)."""
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.access_dependency import get_config
from app.core.access import no_access_message
from app.db.session import get_db
from app.services.access_service import AccessService

router = APIRouter(tags=["access"])


@router.get("/me")
async def me(request: Request):
    cfg, user = get_config(), getattr(request.state, "user", None)
    if cfg.effective_mode == "off" or not user:
        return {"enabled": False, "enforcing": False, "mode": cfg.effective_mode, "role": "admin", "email": None, "name": None}
    out = {"enabled": True, "enforcing": cfg.effective_mode == "enforce", "mode": cfg.effective_mode, "role": user["role"] or "none", "email": user["email"], "name": user["name"] or user["email"],
           "via": user.get("via"), "groups": user.get("groups") or []}
    if not user["role"]:
        out["message"] = no_access_message(cfg)                 # which Okta group to ask for
    return out


@router.get("/access/overview")
async def overview(db: AsyncSession = Depends(get_db)):
    return await AccessService(db).overview(get_config())


@router.get("/access/audit")
async def audit(email: str | None = None, only_blocked: bool = False, only_changes: bool = False, limit: int = Query(200, ge=1, le=500), db: AsyncSession = Depends(get_db)):
    return {"rows": await AccessService(db).audit(email, only_blocked, only_changes, limit)}


@router.get("/access/audit.csv")
async def audit_csv(email: str | None = None, only_blocked: bool = False, only_changes: bool = False, db: AsyncSession = Depends(get_db)):
    text = await AccessService(db).audit_csv(email=email, only_blocked=only_blocked, only_changes=only_changes, limit=500)
    return PlainTextResponse(text, media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="tab-audit-log.csv"'})
