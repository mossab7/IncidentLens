"""make Alertmanager lifecycle deduplication transaction-safe

Revision ID: 0002_alert_lifecycle
Revises: 0001_initial
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002_alert_lifecycle"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "incident_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "incident_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("incidents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(64), nullable=False),
        sa.Column("data", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_incident_events_incident_created", "incident_events", ["incident_id", "created_at"]
    )
    op.add_column("alert_receipts", sa.Column("source_key", sa.String(64), nullable=True))
    op.execute("UPDATE alert_receipts SET source_key = payload_hash")
    op.alter_column("alert_receipts", "source_key", nullable=False)
    op.drop_constraint("uq_alert_receipt_payload", "alert_receipts", type_="unique")
    op.create_unique_constraint(
        "uq_alert_receipt_source", "alert_receipts", ["workspace_id", "source_key"]
    )
    # One current lifecycle per alert key. A subsequent firing after resolution is a new incident.
    op.execute(
        "CREATE UNIQUE INDEX uq_open_incident_alert_key ON incidents (workspace_id, fingerprint) "
        "WHERE status <> 'resolved' AND fingerprint IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX uq_open_incident_alert_key")
    op.drop_constraint("uq_alert_receipt_source", "alert_receipts", type_="unique")
    op.drop_column("alert_receipts", "source_key")
    op.create_unique_constraint(
        "uq_alert_receipt_payload", "alert_receipts", ["workspace_id", "payload_hash"]
    )
    op.drop_table("incident_events")
