import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models.analysis import LoginSession, User

router = APIRouter(prefix="/auth", tags=["Authentication"])
COOKIE = "sentinel_session"
DURATION = timedelta(hours=12)


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=10, max_length=200)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=32768, r=8, p=1,
                          maxmem=64 * 1024 * 1024).hex()


def login_session(db, user, response):
    token = secrets.token_urlsafe(32)
    current = datetime.now(timezone.utc)
    db.execute(delete(LoginSession).where(LoginSession.expires_at <= current))
    db.add(LoginSession(token_hash=digest(token), user_id=user.id, expires_at=current + DURATION))
    db.commit()
    response.set_cookie(COOKIE, token, max_age=int(DURATION.total_seconds()),
                        httponly=True, samesite="strict", secure=settings.secure_cookies)
    return {"username": user.username}


@router.get("/session")
def session(db: Session = Depends(get_db)):
    user = db.info.get("user")
    return {"required": settings.require_auth, "username": user.username if user else None}


@router.post("/register", status_code=201)
def register(payload: Credentials, response: Response, db: Session = Depends(get_db)):
    salt = secrets.token_hex(16)
    user = User(username=payload.username.lower(), password_hash=salt + ":" + password_hash(payload.password, salt))
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "That username is already in use.") from exc
    return login_session(db, user, response)


@router.post("/login")
def login(payload: Credentials, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == payload.username.lower()))
    salt, stored = user.password_hash.split(":") if user else ("0" * 32, "0" * 128)
    valid = hmac.compare_digest(stored, password_hash(payload.password, salt))
    if not user or not valid:
        raise HTTPException(401, "Invalid username or password.")
    return login_session(db, user, response)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    if token := request.cookies.get(COOKIE):
        db.execute(delete(LoginSession).where(LoginSession.token_hash == digest(token)))
        db.commit()
    response.delete_cookie(COOKIE)
