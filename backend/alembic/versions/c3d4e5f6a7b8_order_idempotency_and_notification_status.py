"""Add order idempotency_key and notification delivery_status/retry_count fields."""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c3d4e5f6a7b8"
down_revision: Union[str, Sequence[str], None] = "b2c3d4e5f6a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("idempotency_key", sa.String(length=120), nullable=True))
    op.create_index("ix_orders_idempotency_key", "orders", ["idempotency_key"], unique=True)

    op.add_column(
        "notifications",
        sa.Column("delivery_status", sa.String(length=20), nullable=False, server_default="sent"),
    )
    op.add_column(
        "notifications",
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("notifications", sa.Column("last_error", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("notifications", "last_error")
    op.drop_column("notifications", "retry_count")
    op.drop_column("notifications", "delivery_status")
    op.drop_index("ix_orders_idempotency_key", table_name="orders")
    op.drop_column("orders", "idempotency_key")
