"""Fence stale chat workers after claim or lease recovery.

Revision ID: 0006_chat_claim_fence
Revises: 0005_chat
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006_chat_claim_fence"
down_revision = "0005_chat"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "chat_turns",
        sa.Column("claim_generation", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "chat_turns",
        sa.Column("claim_token", postgresql.UUID(as_uuid=True), nullable=True),
    )
    # A pre-upgrade running turn may still have a live worker. Give it an owner
    # token so any later claim rotates the fence and prevents stale finalization.
    op.execute(
        "UPDATE chat_turns SET claim_generation = 1, claim_token = gen_random_uuid() "
        "WHERE status = 'running'"
    )
    op.alter_column("chat_turns", "claim_generation", server_default=None)


def downgrade() -> None:
    op.drop_column("chat_turns", "claim_token")
    op.drop_column("chat_turns", "claim_generation")
