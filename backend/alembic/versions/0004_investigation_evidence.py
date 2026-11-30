"""persist workspace-owned investigation evidence

Revision ID: 0004_investigation_evidence
Revises: 0003_knowledge
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004_investigation_evidence"
down_revision = "0003_knowledge"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_investigation_id_workspace", "investigations", ["id", "workspace_id"]
    )
    op.create_table(
        "investigation_evidence",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("investigation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tool", sa.String(80), nullable=False),
        sa.Column("provenance", sa.String(1000), nullable=False),
        sa.Column("content", postgresql.JSONB(), nullable=False),
        sa.Column(
            "captured_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["investigation_id", "workspace_id"],
            ["investigations.id", "investigations.workspace_id"],
            ondelete="CASCADE",
            name="fk_evidence_investigation_workspace",
        ),
    )
    op.create_index(
        "ix_evidence_investigation_workspace",
        "investigation_evidence",
        ["investigation_id", "workspace_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_evidence_investigation_workspace", table_name="investigation_evidence")
    op.drop_table("investigation_evidence")
    op.drop_constraint("uq_investigation_id_workspace", "investigations", type_="unique")
