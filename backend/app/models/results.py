from sqlalchemy import ForeignKey, ForeignKeyConstraint, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Dependency(Base):
    __tablename__ = "dependencies"

    scan_id: Mapped[int] = mapped_column(ForeignKey("analyses.scan_id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    data: Mapped[dict] = mapped_column(JSON)


class DependencyRelationship(Base):
    __tablename__ = "dependency_relationships"
    __table_args__ = (
        ForeignKeyConstraint(["scan_id", "parent"], ["dependencies.scan_id", "dependencies.position"], ondelete="CASCADE"),
        ForeignKeyConstraint(["scan_id", "child"], ["dependencies.scan_id", "dependencies.position"], ondelete="CASCADE"),
    )

    scan_id: Mapped[int] = mapped_column(primary_key=True)
    parent: Mapped[int] = mapped_column(primary_key=True)
    child: Mapped[int] = mapped_column(primary_key=True)


class Finding(Base):
    __tablename__ = "findings"

    scan_id: Mapped[int] = mapped_column(ForeignKey("analyses.scan_id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    data: Mapped[dict] = mapped_column(JSON)
