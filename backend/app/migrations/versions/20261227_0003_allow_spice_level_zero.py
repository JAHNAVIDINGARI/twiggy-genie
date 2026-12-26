"""allow spice level zero

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-27
"""

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.drop_constraint(op.f("ck_dishes_spice_level_range"), "dishes", type_="check")
    op.create_check_constraint(
        op.f("ck_dishes_spice_level_range"), "dishes", "spice_level BETWEEN 0 AND 5"
    )


def downgrade() -> None:
    # Fails if dishes with spice level 0 exist, instead of changing their data.
    op.drop_constraint(op.f("ck_dishes_spice_level_range"), "dishes", type_="check")
    op.create_check_constraint(
        op.f("ck_dishes_spice_level_range"), "dishes", "spice_level BETWEEN 1 AND 5"
    )
