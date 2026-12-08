import hashlib
from datetime import datetime, timezone

from fastapi import Request
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.models.analysis import LoginSession, User

engine = create_engine(settings.database_url, pool_pre_ping=True)

if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db(request: Request):
    with SessionLocal() as db:
        if token := request.cookies.get("sentinel_session"):
            token_hash = hashlib.sha256(token.encode()).hexdigest()
            db.info["user"] = db.scalar(
                select(User).join(LoginSession).where(
                    LoginSession.token_hash == token_hash,
                    LoginSession.expires_at > datetime.now(timezone.utc),
                )
            )
        yield db
