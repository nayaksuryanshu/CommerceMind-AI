"""Add optional product brands.

Revision ID: 71acb904d9e7
Revises: 2c773a4e8f91
"""
from alembic import op
import sqlalchemy as sa


revision = "71acb904d9e7"
down_revision = "2c773a4e8f91"
branch_labels = None
depends_on = None


def upgrade():
    columns = {
        column["name"]
        for column in sa.inspect(op.get_bind()).get_columns("products")
    }
    if "brand" not in columns:
        op.add_column(
            "products",
            sa.Column("brand", sa.String(length=120), nullable=True),
        )


def downgrade():
    raise RuntimeError(
        "Product brand migration is non-reversible to avoid dropping catalog data."
    )
