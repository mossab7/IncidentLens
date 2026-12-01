"""add bounded shared workspace rate-limit counters

Revision ID: 0008_workspace_rate_limits
Revises: 0007_incident_workspace
"""

import sqlalchemy as sa
from alembic import op

revision = "0008_workspace_rate_limits"
down_revision = "0007_incident_workspace"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "workspace_rate_limits",
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("route_class", sa.String(length=32), nullable=False),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "route_class IN ('general', 'expensive', 'alertmanager')",
            name="ck_workspace_rate_limit_route_class",
        ),
        sa.CheckConstraint("request_count >= 0", name="ck_workspace_rate_limit_request_count"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("workspace_id", "route_class"),
    )


def downgrade() -> None:
    op.drop_table("workspace_rate_limits")
