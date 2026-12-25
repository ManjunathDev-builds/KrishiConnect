"""Make business_subscriptions started_at and expires_at nullable for review of legacy/pending records."""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "9a4c1e2f8b10"
down_revision: Union[str, Sequence[str], None] = "8dbd73ad414b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("business_subscriptions") as batch_op:
        batch_op.alter_column("started_at", existing_type=sa.DateTime(timezone=True), nullable=True)
        batch_op.alter_column("expires_at", existing_type=sa.DateTime(timezone=True), nullable=True)


def downgrade() -> None:
    with op.batch_alter_table("business_subscriptions") as batch_op:
        batch_op.alter_column("expires_at", existing_type=sa.DateTime(timezone=True), nullable=False)
        batch_op.alter_column("started_at", existing_type=sa.DateTime(timezone=True), nullable=False)
