"""Add checkout idempotency and unique payment ownership.

Revision ID: 2c773a4e8f91
Revises: 0398721de192
"""
from alembic import op
import sqlalchemy as sa


revision = "2c773a4e8f91"
down_revision = "0398721de192"
branch_labels = None
depends_on = None


def _unique_constraints(table_name):
    return {
        constraint["name"]
        for constraint in sa.inspect(op.get_bind()).get_unique_constraints(table_name)
    }


def upgrade():
    inspector = sa.inspect(op.get_bind())
    order_columns = {column["name"] for column in inspector.get_columns("orders")}
    order_constraints = _unique_constraints("orders")
    if "checkout_key" not in order_columns or "uq_order_checkout_key" not in order_constraints:
        with op.batch_alter_table("orders") as batch:
            if "checkout_key" not in order_columns:
                batch.add_column(sa.Column("checkout_key", sa.String(length=64), nullable=True))
            if "uq_order_checkout_key" not in order_constraints:
                batch.create_unique_constraint(
                    "uq_order_checkout_key",
                    ["user_id", "checkout_key"],
                )

    payment_constraints = _unique_constraints("payments")
    if "uq_payment_order" not in payment_constraints:
        duplicate = op.get_bind().execute(
            sa.text(
                "SELECT order_id FROM payments "
                "GROUP BY order_id HAVING COUNT(*) > 1 LIMIT 1"
            )
        ).first()
        if duplicate:
            raise RuntimeError(
                "Cannot enforce one payment per order: duplicate payment rows exist. "
                "Review those rows before applying this migration."
            )
        with op.batch_alter_table("payments") as batch:
            batch.create_unique_constraint("uq_payment_order", ["order_id"])


def downgrade():
    raise RuntimeError(
        "Checkout idempotency migration cannot be downgraded because it could remove "
        "data-integrity guarantees."
    )
