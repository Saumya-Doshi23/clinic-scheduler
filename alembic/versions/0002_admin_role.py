"""allow the admin role"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def change(roles: str) -> None:
    op.drop_constraint("ck_user_role", "users")
    op.create_check_constraint("ck_user_role", "users", f"role IN ({roles})")


def upgrade() -> None:
    change("'patient', 'doctor', 'reception', 'admin'")


def downgrade() -> None:
    op.execute("DELETE FROM users WHERE role = 'admin'")
    change("'patient', 'doctor', 'reception'")
