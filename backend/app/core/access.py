"""Who is asking, and what they may do in Tab.

Tab sits behind an Okta sign-in gate (oauth2-proxy). The gate hands each request on with the person's signed Okta ID token in the
Authorization header. This module checks that token itself (so the roles can't be bypassed by anyone who reaches the app another way),
turns Okta groups into a role, and decides what each role may do.

Two roles:
  admin   - everything
  viewer  - look at everything and use Ask Tab; change nothing

Three modes (AUTH_MODE), so it can be rolled out safely:
  off     - no checks at all (how Tab behaved before roles existed)
  log     - check and record who does what, and note what WOULD be blocked, but never block
  enforce - block what a role may not do

No third-party JWT library is needed: the token's RSA signature is checked with `cryptography`, which Tab already uses.
"""
import asyncio
import base64
import json
import os
import time
from dataclasses import dataclass, field

API = "/api/v1"
PUBLIC_PATHS = (f"{API}/reclamation/respond",)            # the signed Slack reply page: protected by its own token, opened by employees
ME_PATH = f"{API}/me"                                      # anyone signed in may ask who they are, even with no role (that's how the page shows "no access")
ADMIN_ONLY_PREFIXES = (f"{API}/access",)                   # who has signed in, and the audit log
VIEWER_POST_PATHS = (f"{API}/assistant/chat", f"{API}/assistant/run")   # asking questions changes nothing
SAFE_METHODS = ("GET", "HEAD", "OPTIONS")
LEEWAY_SECONDS = 60
MODES = ("off", "log", "enforce")


class TokenError(Exception):
    """The sign-in token is missing, malformed, forged, for another app, or expired."""


class VerifierUnavailable(Exception):
    """Tab couldn't fetch Okta's signing keys, so it can't tell whether a token is genuine."""


def _split(value) -> tuple:
    return tuple(x.strip() for x in str(value or "").replace(";", ",").split(",") if x.strip())


@dataclass(frozen=True)
class AccessConfig:
    mode: str = "off"
    issuer: str = ""
    audience: str = ""
    admin_groups: tuple = ()
    viewer_groups: tuple = ()
    break_glass: tuple = ()                 # emails that are always admins, so a group slip can't lock everyone out
    groups_claim: str = "groups"
    unknown_mode: str = ""                  # what was written, if it wasn't one of the three words

    @classmethod
    def from_env(cls, env=None):
        env = os.environ if env is None else env
        raw = str(env.get("AUTH_MODE") or "off").strip().lower()
        return cls(mode=raw if raw in MODES else "log", unknown_mode="" if raw in MODES else raw,
                   issuer=str(env.get("OIDC_ISSUER") or "").strip().rstrip("/"), audience=str(env.get("OIDC_AUDIENCE") or "").strip(),
                   admin_groups=_split(env.get("ADMIN_GROUPS")), viewer_groups=_split(env.get("VIEWER_GROUPS")),
                   break_glass=tuple(e.lower() for e in _split(env.get("BREAK_GLASS_ADMINS"))), groups_claim=str(env.get("OIDC_GROUPS_CLAIM") or "groups").strip() or "groups")

    @property
    def cannot_verify(self) -> bool:
        return self.mode != "off" and not (self.issuer and self.audience)

    @property
    def no_admin_source(self) -> bool:
        return not self.admin_groups and not self.break_glass

    @property
    def problem(self):
        """Something wrong with the settings, in words for an admin (or None)."""
        if self.unknown_mode:
            return f"AUTH_MODE is '{self.unknown_mode}', which isn't off, log or enforce. Tab is treating it as 'log' (nothing is blocked)."
        if self.cannot_verify:
            return "OIDC_ISSUER and OIDC_AUDIENCE (your Okta app's client ID) must both be set before sign-ins can be checked."
        if self.mode == "enforce" and self.no_admin_source:
            return "No admin group or break-glass admin is set, so nobody could manage Tab. Tab is staying in 'log' mode (nothing is blocked) until one is."
        return None

    @property
    def effective_mode(self) -> str:
        """What Tab actually does, which can be gentler than what was asked for when the settings would lock everyone out."""
        if self.mode == "enforce" and self.no_admin_source and not self.cannot_verify:
            return "log"
        return self.mode


@dataclass
class Identity:
    email: str
    name: str = ""
    groups: tuple = ()
    sub: str = ""


@dataclass
class Decision:
    allowed: bool = True            # may this person do this?
    block: bool = False             # is Tab actually stopping them? (False in log mode even when allowed is False)
    status: int = 200
    reason: str = ""
    identity: Identity = None
    role: str = None
    via: str = None                 # why: break_glass | admin_group | viewer_group
    record: bool = False            # write this to the audit log


# ------------------------------------------------------------------------------------------------ the token
def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def parse_token(token: str):
    parts = str(token or "").split(".")
    if len(parts) != 3:
        raise TokenError("That isn't a sign-in token.")
    try:
        return json.loads(_b64d(parts[0])), json.loads(_b64d(parts[1])), _b64d(parts[2]), f"{parts[0]}.{parts[1]}".encode()
    except Exception:
        raise TokenError("That sign-in token can't be read.")


def verify_rs256(signing_input: bytes, signature: bytes, jwk: dict) -> None:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding, rsa
    try:
        key = rsa.RSAPublicNumbers(int.from_bytes(_b64d(jwk["e"]), "big"), int.from_bytes(_b64d(jwk["n"]), "big")).public_key()
        key.verify(signature, signing_input, padding.PKCS1v15(), hashes.SHA256())
    except (InvalidSignature, KeyError, ValueError):
        raise TokenError("The sign-in token's signature doesn't check out.")


def identity_from_claims(p: dict, cfg: AccessConfig, now: float) -> Identity:
    if str(p.get("iss") or "").rstrip("/") != cfg.issuer:
        raise TokenError("The sign-in was issued by a different service than Tab expects.")
    aud = p.get("aud")
    if cfg.audience not in (aud if isinstance(aud, list) else [aud]):
        raise TokenError("The sign-in was issued for a different app.")
    exp = p.get("exp")
    if not isinstance(exp, (int, float)) or now > exp + LEEWAY_SECONDS:
        raise TokenError("The sign-in has expired.")
    nbf = p.get("nbf")
    if isinstance(nbf, (int, float)) and now + LEEWAY_SECONDS < nbf:
        raise TokenError("The sign-in isn't valid yet.")
    email = str(p.get("email") or p.get("preferred_username") or "").strip().lower()
    if not email:
        raise TokenError("The sign-in doesn't say who you are (no email).")
    raw = p.get(cfg.groups_claim)
    groups = tuple(str(g) for g in (raw if isinstance(raw, list) else [raw] if raw else []))
    return Identity(email=email, name=str(p.get("name") or "").strip(), groups=groups, sub=str(p.get("sub") or ""))


async def verify_token(token: str, cfg: AccessConfig, jwks, now: float = None) -> Identity:
    header, payload, signature, signing_input = parse_token(token)
    if header.get("alg") != "RS256":
        raise TokenError("The sign-in token uses a signing method Tab doesn't accept.")
    verify_rs256(signing_input, signature, await jwks.key_for(header.get("kid")))
    return identity_from_claims(payload, cfg, time.time() if now is None else now)


async def fetch_jwks(issuer: str) -> dict:
    import httpx
    async with httpx.AsyncClient(timeout=8) as client:
        meta = (await client.get(issuer.rstrip("/") + "/.well-known/openid-configuration")).json()
        return (await client.get(meta["jwks_uri"])).json()


class JwksCache:
    """Okta's public signing keys, fetched when first needed, kept for an hour, and re-fetched (at most once a minute) when a token names a key we don't have."""

    def __init__(self, issuer: str, fetch=None, ttl: float = 3600, min_refresh: float = 60, clock=time.time):
        self.issuer, self.fetch, self.ttl, self.min_refresh, self.clock = issuer, fetch or fetch_jwks, ttl, min_refresh, clock
        self.keys, self.fetched_at, self._lock = None, 0.0, asyncio.Lock()

    async def _refresh(self, now: float) -> None:
        try:
            data = await self.fetch(self.issuer)
            self.keys = {k["kid"]: k for k in data.get("keys", []) if k.get("kty") == "RSA" and k.get("kid")}
            self.fetched_at = now
        except Exception:
            if self.keys is None:
                raise VerifierUnavailable("Tab couldn't fetch Okta's signing keys.")
            self.fetched_at = now - self.ttl + self.min_refresh          # keep using the old keys, and try again soon

    async def key_for(self, kid):
        async with self._lock:
            now = self.clock()
            if self.keys is None or now - self.fetched_at > self.ttl:
                await self._refresh(now)
            key = self.keys.get(kid)
            if key is None and now - self.fetched_at >= self.min_refresh:
                await self._refresh(now)
                key = self.keys.get(kid)
        if key is None:
            raise TokenError("The sign-in was made with a key Tab doesn't recognise.")
        return key


# ------------------------------------------------------------------------------------------------ roles and permissions
def role_source(identity: Identity, cfg: AccessConfig):
    """(role, why): 'admin', 'viewer' or None, and what decided it. A break-glass email is always an admin; otherwise the person's Okta groups decide, and admin wins."""
    if identity.email in cfg.break_glass:
        return "admin", "break_glass"
    mine = {g.lower() for g in identity.groups}
    if mine & {g.lower() for g in cfg.admin_groups}:
        return "admin", "admin_group"
    if mine & {g.lower() for g in cfg.viewer_groups}:
        return "viewer", "viewer_group"
    return None, None


def role_for(identity: Identity, cfg: AccessConfig):
    return role_source(identity, cfg)[0]


def may(role: str, method: str, path: str):
    """(allowed, reason) for a signed-in person with a role."""
    if role == "admin":
        return True, ""
    if any(path == p or path.startswith(p + "/") for p in ADMIN_ONLY_PREFIXES):          # whole path segments: /access and /access/..., not /accessories
        return False, "That page is for admins."
    if method.upper() in SAFE_METHODS or (method.upper() == "POST" and path.rstrip("/") in VIEWER_POST_PATHS):
        return True, ""
    return False, "View-only access: ask a Tab admin to make this change."


def bearer(headers) -> str:
    value = str(headers.get("authorization") or headers.get("Authorization") or "")
    return value[7:].strip() if value[:7].lower() == "bearer " else ""


def no_access_message(cfg: AccessConfig) -> str:
    wanted = " or ".join(g for g in (cfg.viewer_groups[:1] + cfg.admin_groups[:1]) if g) or "a Tab group"
    return f"You're signed in, but you haven't been given access to Tab. Ask for {wanted} in Okta."


async def authorize(cfg: AccessConfig, jwks, method: str, path: str, headers, now: float = None) -> Decision:
    """The decision for one request. Never raises: a request that can't be checked is either allowed (log mode) or turned away with a plain reason (enforce)."""
    mode = cfg.effective_mode
    if mode == "off" or any(path == p or path.rstrip("/") == p for p in PUBLIC_PATHS):
        return Decision()
    enforce = mode == "enforce"
    if cfg.cannot_verify:
        return Decision(allowed=not enforce, block=enforce, status=503, reason=cfg.problem) if enforce else Decision()

    def refused(status, reason, identity=None, role=None, via=None):
        return Decision(allowed=False, block=enforce, status=status, reason=reason, identity=identity, role=role, via=via, record=identity is not None)

    token = bearer(headers)
    if not token:
        return refused(401, "Sign in to continue.")
    try:
        identity = await verify_token(token, cfg, jwks, now)
    except TokenError as exc:
        return refused(401, f"{exc} Reload the page to sign in again.")
    except VerifierUnavailable:
        return refused(503, "Tab couldn't check your sign-in just now. Try again in a minute.")
    role, via = role_source(identity, cfg)
    if path.rstrip("/") == ME_PATH:
        return Decision(identity=identity, role=role, via=via)
    if role is None:
        return refused(403, no_access_message(cfg), identity)
    allowed, reason = may(role, method, path)
    if not allowed:
        return Decision(allowed=False, block=enforce, status=403, reason=reason, identity=identity, role=role, via=via, record=True)
    return Decision(identity=identity, role=role, via=via, record=method.upper() not in SAFE_METHODS)
