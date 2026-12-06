"""workspace-scoped persisted investigation chat

Revision ID: 0005_chat
Revises: 0004_investigation_evidence
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005_chat"
down_revision = "0004_investigation_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chat_turns",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("investigation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("client_turn_id", sa.String(64), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("user_text", sa.String(4000), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("assistant_text", sa.String(16000), nullable=True),
        sa.Column("evidence_ids", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("failure_code", sa.String(80), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "workspace_id", "investigation_id", "client_turn_id", name="uq_chat_turn_idempotency"
        ),
        sa.UniqueConstraint("id", "workspace_id", name="uq_chat_turn_id_workspace"),
        sa.ForeignKeyConstraint(
            ["investigation_id", "workspace_id"],
            ["investigations.id", "investigations.workspace_id"],
            ondelete="CASCADE",
            name="fk_chat_turn_investigation_workspace",
        ),
    )
    op.create_index("ix_chat_turns_workspace_status", "chat_turns", ["workspace_id", "status"])
    op.create_table(
        "chat_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("turn_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("data", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["turn_id", "workspace_id"],
            ["chat_turns.id", "chat_turns.workspace_id"],
            ondelete="CASCADE",
            name="fk_chat_event_turn_workspace",
        ),
    )
    op.create_index("ix_chat_events_turn_id", "chat_events", ["turn_id", "id"])


def downgrade() -> None:
    op.drop_index("ix_chat_events_turn_id", table_name="chat_events")
    op.drop_table("chat_events")
    op.drop_index("ix_chat_turns_workspace_status", table_name="chat_turns")
    op.drop_table("chat_turns")
