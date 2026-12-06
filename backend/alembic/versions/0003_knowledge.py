"""workspace knowledge sources and embedded chunks

Revision ID: 0003_knowledge
Revises: 0002_alert_lifecycle
"""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision = "0003_knowledge"
down_revision = "0002_alert_lifecycle"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "knowledge_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("source_uri", sa.String(2048)),
        sa.Column("author", sa.String(240)),
        sa.Column("license", sa.String(120)),
        sa.Column("source_key", sa.String(64), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("media_type", sa.String(80), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("workspace_id", "source_key", name="uq_knowledge_source_key"),
        sa.UniqueConstraint("id", "workspace_id", name="uq_knowledge_source_id_workspace"),
    )
    op.create_index(
        "ix_knowledge_sources_workspace", "knowledge_sources", ["workspace_id", "created_at"]
    )
    op.create_table(
        "knowledge_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("heading", sa.String(500)),
        sa.Column("content", sa.String(8000), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("embedding", Vector(768), nullable=False),
        sa.Column("embedding_model", sa.String(160), nullable=False),
        sa.Column("embedding_version", sa.String(160), nullable=False),
        sa.Column("embedding_dimensions", sa.Integer(), nullable=False),
        sa.Column("search_vector", postgresql.TSVECTOR(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["source_id", "workspace_id"],
            ["knowledge_sources.id", "knowledge_sources.workspace_id"],
            ondelete="CASCADE",
            name="fk_knowledge_chunk_source_workspace",
        ),
        sa.UniqueConstraint("source_id", "ordinal", name="uq_knowledge_chunk_ordinal"),
        sa.CheckConstraint("embedding_dimensions = 768", name="ck_knowledge_embedding_dimensions"),
        sa.CheckConstraint(
            "length(content) > 0 AND length(content) <= 8000",
            name="ck_knowledge_chunk_content_length",
        ),
    )
    op.execute(
        "CREATE INDEX ix_knowledge_chunks_embedding ON knowledge_chunks "
        "USING hnsw (embedding vector_cosine_ops)"
    )
    op.create_index("ix_knowledge_chunks_workspace", "knowledge_chunks", ["workspace_id"])
    op.create_index(
        "ix_knowledge_chunks_search",
        "knowledge_chunks",
        ["search_vector"],
        postgresql_using="gin",
    )
    op.execute(
        "CREATE FUNCTION knowledge_chunks_search_vector_update() RETURNS trigger "
        "LANGUAGE plpgsql AS $$ BEGIN NEW.search_vector := to_tsvector('english', "
        "coalesce(NEW.heading, '') || ' ' || NEW.content); RETURN NEW; END $$"
    )
    op.execute(
        "CREATE TRIGGER knowledge_chunks_search_vector_trigger BEFORE INSERT OR UPDATE OF "
        "heading, content ON knowledge_chunks FOR EACH ROW EXECUTE FUNCTION "
        "knowledge_chunks_search_vector_update()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER knowledge_chunks_search_vector_trigger ON knowledge_chunks")
    op.execute("DROP FUNCTION knowledge_chunks_search_vector_update()")
    op.drop_table("knowledge_chunks")
    op.drop_table("knowledge_sources")
