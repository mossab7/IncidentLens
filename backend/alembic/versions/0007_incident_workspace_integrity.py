"""enforce workspace ownership for incident-linked rows

Revision ID: 0007_incident_workspace
Revises: 0006_chat_claim_fence
"""

from alembic import op

revision = "0007_incident_workspace"
down_revision = "0006_chat_claim_fence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint("uq_incident_id_workspace", "incidents", ["id", "workspace_id"])
    op.drop_constraint("investigations_incident_id_fkey", "investigations", type_="foreignkey")
    op.create_foreign_key(
        "fk_investigation_incident_workspace",
        "investigations",
        "incidents",
        ["incident_id", "workspace_id"],
        ["id", "workspace_id"],
        ondelete="CASCADE",
    )
    op.drop_constraint("alert_receipts_incident_id_fkey", "alert_receipts", type_="foreignkey")
    op.create_foreign_key(
        "fk_alert_receipt_incident_workspace",
        "alert_receipts",
        "incidents",
        ["incident_id", "workspace_id"],
        ["id", "workspace_id"],
        ondelete="CASCADE",
    )
    op.drop_constraint("incident_events_incident_id_fkey", "incident_events", type_="foreignkey")
    op.create_foreign_key(
        "fk_incident_event_incident_workspace",
        "incident_events",
        "incidents",
        ["incident_id", "workspace_id"],
        ["id", "workspace_id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_incident_event_incident_workspace", "incident_events", type_="foreignkey"
    )
    op.create_foreign_key(
        "incident_events_incident_id_fkey",
        "incident_events",
        "incidents",
        ["incident_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_constraint("fk_alert_receipt_incident_workspace", "alert_receipts", type_="foreignkey")
    op.create_foreign_key(
        "alert_receipts_incident_id_fkey",
        "alert_receipts",
        "incidents",
        ["incident_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_constraint("fk_investigation_incident_workspace", "investigations", type_="foreignkey")
    op.create_foreign_key(
        "investigations_incident_id_fkey",
        "investigations",
        "incidents",
        ["incident_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_constraint("uq_incident_id_workspace", "incidents", type_="unique")
