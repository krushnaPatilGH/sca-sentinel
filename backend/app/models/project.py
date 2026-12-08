from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]= mapped_column(String(255), nullable=False)
    repository: Mapped[str | None] = mapped_column(
        String(2048),
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    owner_id: Mapped[int | None] = mapped_column(
        ForeignKey('users.id', ondelete='CASCADE'), nullable=True, index=True
    )

    scans: Mapped[list["Scan"]] = relationship( # type: ignore
        back_populates="project",
        cascade="all, delete-orphan"
    )
