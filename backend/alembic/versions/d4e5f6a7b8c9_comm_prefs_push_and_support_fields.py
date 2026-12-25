"""Add notification preferences, push tokens, order messages, and support ticket metadata."""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d4e5f6a7b8c9"
down_revision: Union[str, Sequence[str], None] = "c3d4e5f6a7b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("notifications", sa.Column("category", sa.String(length=30), nullable=False, server_default="orders"))
    op.add_column("notifications", sa.Column("dedupe_key", sa.String(length=140), nullable=True))
    op.create_index("ix_notifications_dedupe_key", "notifications", ["dedupe_key"], unique=True)

    op.add_column("support_tickets", sa.Column("category", sa.String(length=40), nullable=False, server_default="general"))
    op.add_column("support_tickets", sa.Column("priority", sa.String(length=20), nullable=False, server_default="medium"))
    op.add_column("support_tickets", sa.Column("attachment_url", sa.String(length=300), nullable=True))
    op.add_column("support_tickets", sa.Column("assigned_to", sa.String(length=36), nullable=True))

    op.create_table(
        "notification_preferences",
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("orders_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("payments_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("delivery_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("farmtrust_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("subscriptions_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("support_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("push_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("email_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("sms_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )

    op.create_table(
        "device_push_tokens",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("expo_push_token", sa.String(length=200), nullable=False),
        sa.Column("platform", sa.String(length=20), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("expo_push_token"),
    )
    op.create_index("ix_device_push_tokens_user_id", "device_push_tokens", ["user_id"])

    op.create_table(
        "order_messages",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("order_id", sa.String(length=36), nullable=False),
        sa.Column("sender_id", sa.String(length=36), nullable=False),
        sa.Column("sender_role", sa.String(length=20), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sender_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_order_messages_order_id", "order_messages", ["order_id"])


def downgrade() -> None:
    op.drop_index("ix_order_messages_order_id", table_name="order_messages")
    op.drop_table("order_messages")
    op.drop_index("ix_device_push_tokens_user_id", table_name="device_push_tokens")
    op.drop_table("device_push_tokens")
    op.drop_table("notification_preferences")
    op.drop_column("support_tickets", "assigned_to")
    op.drop_column("support_tickets", "attachment_url")
    op.drop_column("support_tickets", "priority")
    op.drop_column("support_tickets", "category")
    op.drop_index("ix_notifications_dedupe_key", table_name="notifications")
    op.drop_column("notifications", "dedupe_key")
    op.drop_column("notifications", "category")
