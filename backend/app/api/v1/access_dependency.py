"""The access check that runs before every Tab route (attached once, on the main router)."""
import logging

from fastapi import HTTPException, Request

from app.core import access as ac
from app.services import access_service

log = logging.getLogger("tab.access")
_state = {"cfg": None, "jwks": None}


def get_config() -> ac.AccessConfig:
    if _state["cfg"] is None:
        _state["cfg"] = ac.AccessConfig.from_env()
        if _state["cfg"].problem:
            log.warning("Access control: %s", _state["cfg"].problem)
        log.info("Access control mode: %s", _state["cfg"].effective_mode)
    return _state["cfg"]


def get_jwks(cfg: ac.AccessConfig) -> ac.JwksCache:
    if _state["jwks"] is None:
        _state["jwks"] = ac.JwksCache(cfg.issuer)
    return _state["jwks"]


def client_ip(request: Request):
    forwarded = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else None)


async def require_access(request: Request) -> None:
    cfg = get_config()
    request.state.user = None
    if cfg.effective_mode == "off":
        return
    decision = await ac.authorize(cfg, get_jwks(cfg) if not cfg.cannot_verify else None, request.method, request.url.path, request.headers)
    if decision.identity is not None:
        request.state.user = {"email": decision.identity.email, "name": decision.identity.name, "role": decision.role, "via": decision.via, "groups": list(decision.identity.groups)}
        await access_service.record(decision, request.method, request.url.path, client_ip(request))
    if decision.block:
        raise HTTPException(status_code=decision.status, detail=decision.reason)
