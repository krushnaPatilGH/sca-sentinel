"""Add repository analysis and project ownership."""

import sqlalchemy as sa
from alembic import op

revision = "2b64f946c1d0"
down_revision = "9e9a97328e9f"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "users", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("username", sa.String(64), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(192), nullable=False),
    )
    op.create_table(
        "login_sessions", sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_login_sessions_user_id", "login_sessions", ["user_id"])
    with op.batch_alter_table("projects") as batch:
        batch.add_column(sa.Column("owner_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_projects_owner_id", "users", ["owner_id"], ["id"], ondelete="CASCADE")
        batch.create_index("ix_projects_owner_id", ["owner_id"])
    op.create_table(
        "analyses", sa.Column("scan_id", sa.Integer(), sa.ForeignKey("scans.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("source", sa.String(12), nullable=False), sa.Column("payload", sa.LargeBinary()),
        sa.Column("report", sa.JSON()), sa.Column("failure", sa.String(400)),
    )


def downgrade():
    op.drop_table("analyses")
    with op.batch_alter_table("projects") as batch:
        batch.drop_index("ix_projects_owner_id")
        batch.drop_constraint("fk_projects_owner_id", type_="foreignkey")
        batch.drop_column("owner_id")
    op.drop_table("login_sessions")
    op.drop_table("users")
