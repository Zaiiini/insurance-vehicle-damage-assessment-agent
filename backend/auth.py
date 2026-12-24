"""Accounts, password hashing and session cookies (standard library only).

- Passwords: scrypt with a random salt per user.
- Sessions: a random token in an HttpOnly cookie; the DB stores only its SHA-256.
- Two portals, two cookies: the policyholder portal and the staff (adjuster) portal each have their own session
  cookie, so one browser can be signed in to both at once (e.g. a tester using two tabs). The frontend says which
  portal a request belongs to with the `X-Portal` header (or `?portal=` on image / PDF links).
- Roles: `claimant` (owns claims) and `adjuster` (reviews all claims). Adjusters are created with
  `python manage.py create-user --role adjuster`, never through the public sign-up endpoint.
"""
import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from config import settings
from db.models import ROLE_ADJUSTER, ROLE_CLAIMANT, AuthSession, Claim, User
from db.session import get_db

_SCRYPT = dict(n=2 ** 14, r=8, p=1)
MIN_PASSWORD = 8

# Portal name == the role allowed to sign in there
PORTALS = (ROLE_CLAIMANT, ROLE_ADJUSTER)
PORTAL_NAMES = {ROLE_CLAIMANT: "policyholder", ROLE_ADJUSTER: "insurance staff"}


def cookie_name(portal: str) -> str:
    return f"{settings.SESSION_COOKIE}_{portal}"


def request_portal(request: Request) -> Optional[str]:
    """Which portal this request belongs to (header from fetch, query param from <img>/<a> links)."""
    p = request.headers.get("x-portal") or request.query_params.get("portal")
    return p if p in PORTALS else None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    # SQLite returns naive datetimes; values are always written in UTC
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------- passwords

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, dklen=32, **_SCRYPT)
    b64 = lambda b: base64.b64encode(b).decode()  # noqa: E731
    return f"scrypt${_SCRYPT['n']}${_SCRYPT['r']}${_SCRYPT['p']}${b64(salt)}${b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, digest = stored.split("$")
        if algo != "scrypt":
            return False
        expected = base64.b64decode(digest)
        actual = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), dklen=len(expected),
                                n=int(n), r=int(r), p=int(p))
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


# A real hash to compare against when the email is unknown, so response time does not reveal accounts
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def normalize_email(email: str) -> str:
    return email.strip().lower()


def create_user(db: Session, email: str, name: str, password: str, role: str = ROLE_CLAIMANT) -> User:
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"Password must be at least {MIN_PASSWORD} characters")
    email = normalize_email(email)
    if db.scalars(select(User).where(User.email == email)).first() is not None:
        raise ValueError("An account with this email already exists")
    user = User(email=email, name=name.strip(), role=role, password_hash=hash_password(password))
    db.add(user)
    db.flush()
    return user


def authenticate(db: Session, email: str, password: str) -> Optional[User]:
    user = db.scalars(select(User).where(User.email == normalize_email(email))).first()
    if user is None:
        verify_password(password, _DUMMY_HASH)
        return None
    if not verify_password(password, user.password_hash) or not user.is_active:
        return None
    return user


# ---------------------------------------------------------------- sessions

def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(db: Session, response: Response, user: User, portal: Optional[str] = None) -> None:
    portal = portal or user.role
    token = secrets.token_urlsafe(32)
    expires = _now() + timedelta(days=settings.SESSION_DAYS)
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id, AuthSession.expires_at < _now()))
    db.add(AuthSession(token_hash=_token_hash(token), user_id=user.id, expires_at=expires))
    db.commit()
    response.set_cookie(cookie_name(portal), token, max_age=settings.SESSION_DAYS * 86400, httponly=True,
                        samesite="lax", secure=settings.COOKIE_SECURE, path="/")


def end_session(db: Session, request: Request, response: Response, portal: str) -> None:
    """Sign out of one portal only; the other portal's session is untouched."""
    token = request.cookies.get(cookie_name(portal))
    if token:
        db.execute(delete(AuthSession).where(AuthSession.token_hash == _token_hash(token)))
        db.commit()
    response.delete_cookie(cookie_name(portal), path="/")


# ---------------------------------------------------------------- dependencies

def _session_user(db: Session, token: Optional[str], portal: str) -> Optional[User]:
    if not token:
        return None
    s = db.get(AuthSession, _token_hash(token))
    if s is None or _as_utc(s.expires_at) < _now() or not s.user.is_active or s.user.role != portal:
        return None
    return s.user


def current_user_optional(request: Request, db: Session = Depends(get_db)) -> Optional[User]:
    portal = request_portal(request)
    if portal:
        return _session_user(db, request.cookies.get(cookie_name(portal)), portal)
    # No portal given (API docs, scripts): use the session if there is exactly one
    users = [u for p in PORTALS if (u := _session_user(db, request.cookies.get(cookie_name(p)), p))]
    return users[0] if len(users) == 1 else None


def current_user(user: Optional[User] = Depends(current_user_optional)) -> User:
    if user is None:
        raise HTTPException(status_code=401, detail="Please sign in")
    return user


def require_adjuster(user: User = Depends(current_user)) -> User:
    if user.role != ROLE_ADJUSTER:
        raise HTTPException(status_code=403, detail="Only insurance adjusters can do this")
    return user


def require_claimant(user: User = Depends(current_user)) -> User:
    if user.role != ROLE_CLAIMANT:
        raise HTTPException(status_code=403, detail="Only policyholders can file claims")
    return user


def is_adjuster(user: User) -> bool:
    return user.role == ROLE_ADJUSTER


def check_claim_access(user: User, claim: Claim) -> None:
    """Adjusters see every claim; claimants only their own. 404 (not 403) so claim ids are not confirmed."""
    if not is_adjuster(user) and claim.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Claim not found")
