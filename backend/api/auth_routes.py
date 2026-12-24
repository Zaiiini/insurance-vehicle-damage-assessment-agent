import hmac

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

import auth
from api import schemas
from api.uploads import validate_email
from config import settings
from db.models import ROLE_ADJUSTER, ROLE_CLAIMANT, User
from db.session import get_db

router = APIRouter(prefix="/auth", tags=["auth"])


def _out(u: User) -> schemas.UserOut:
    return schemas.UserOut(id=u.id, email=u.email, name=u.name, role=u.role)


@router.post("/register", response_model=schemas.UserOut, status_code=201)
def register(payload: schemas.RegisterRequest, response: Response, db: Session = Depends(get_db)):
    """Policyholder sign-up. Adjuster accounts are created by an administrator (manage.py)."""
    if not settings.ALLOW_SIGNUP:
        raise HTTPException(status_code=403, detail="Sign-up is disabled")
    email = validate_email(payload.email)
    try:
        user = auth.create_user(db, email, payload.name, payload.password, ROLE_CLAIMANT)
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=409 if "exists" in str(e) else 422, detail=str(e))
    auth.start_session(db, response, user, ROLE_CLAIMANT)
    return _out(user)


@router.get("/config", response_model=schemas.AuthConfig)
def auth_config():
    """Which sign-up options the frontend should offer."""
    return schemas.AuthConfig(claimant_signup=settings.ALLOW_SIGNUP, staff_signup=bool(settings.STAFF_SIGNUP_CODE))


@router.post("/register/staff", response_model=schemas.UserOut, status_code=201)
def register_staff(payload: schemas.StaffRegisterRequest, response: Response, db: Session = Depends(get_db)):
    """Insurance staff sign-up. Needs the invite code from the administrator (STAFF_SIGNUP_CODE), so a
    policyholder cannot make themselves an adjuster and approve their own claim."""
    if not settings.STAFF_SIGNUP_CODE:
        raise HTTPException(status_code=403,
                            detail="Staff sign-up is switched off. Ask your administrator to create your account.")
    if not hmac.compare_digest(payload.invite_code.strip().encode(), settings.STAFF_SIGNUP_CODE.encode()):
        raise HTTPException(status_code=403, detail="The staff invite code is not correct.")
    email = validate_email(payload.email)
    domain = email.rsplit("@", 1)[-1].lower()
    if settings.STAFF_EMAIL_DOMAINS and domain not in settings.STAFF_EMAIL_DOMAINS:
        raise HTTPException(status_code=403,
                            detail="Use your work email address (" + ", ".join(
                                "@" + d for d in settings.STAFF_EMAIL_DOMAINS) + ").")
    try:
        user = auth.create_user(db, email, payload.name, payload.password, ROLE_ADJUSTER)
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=409 if "exists" in str(e) else 422, detail=str(e))
    auth.start_session(db, response, user, ROLE_ADJUSTER)
    return _out(user)


@router.post("/login", response_model=schemas.UserOut)
def login(payload: schemas.LoginRequest, response: Response, db: Session = Depends(get_db)):
    """Sign in to one portal. An account can only use the portal of its own role."""
    user = auth.authenticate(db, payload.email, payload.password)
    if user is None:
        raise HTTPException(status_code=401, detail="Wrong email or password")
    if user.role != payload.portal:
        other = "insurance staff" if user.role == "adjuster" else "policyholder"
        raise HTTPException(status_code=403,
                            detail=f"This is a {other} account. Use the {other} sign-in page instead.")
    auth.start_session(db, response, user, payload.portal)
    return _out(user)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    """Sign out of the portal named in X-Portal (or ?portal=); without one, out of both."""
    for portal in [auth.request_portal(request)] if auth.request_portal(request) else auth.PORTALS:
        auth.end_session(db, request, response, portal)


@router.get("/me", response_model=schemas.UserOut)
def me(user: User = Depends(auth.current_user)):
    return _out(user)
