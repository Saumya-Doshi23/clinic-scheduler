"""attempts, for rate limiting"""

import sqlalchemy as sa

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("key", sa.String(length=120), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for column in ("key", "at"):
        op.create_index(f"ix_attempts_{column}", "attempts", [column])


def downgrade() -> None:
    op.drop_table("attempts")
