"""Persist scan dependencies, relationships, and findings."""

from alembic import op
import sqlalchemy as sa

revision = "938ce7426831"
down_revision = "2b64f946c1d0"
branch_labels = None
depends_on = None


def upgrade():
    for table in ("dependencies", "findings"):
        op.create_table(
            table,
            sa.Column("scan_id", sa.Integer(), sa.ForeignKey("analyses.scan_id", ondelete="CASCADE"), primary_key=True),
            sa.Column("position", sa.Integer(), primary_key=True),
            sa.Column("data", sa.JSON(), nullable=False),
        )
    op.create_table(
        "dependency_relationships",
        sa.Column("scan_id", sa.Integer(), primary_key=True),
        sa.Column("parent", sa.Integer(), primary_key=True),
        sa.Column("child", sa.Integer(), primary_key=True),
        sa.ForeignKeyConstraint(("scan_id", "parent"), ("dependencies.scan_id", "dependencies.position"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(("scan_id", "child"), ("dependencies.scan_id", "dependencies.position"), ondelete="CASCADE"),
    )


def downgrade():
    op.drop_table("dependency_relationships")
    op.drop_table("findings")
    op.drop_table("dependencies")
