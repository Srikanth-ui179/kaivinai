"""phase_3_schema_baseline

Revision ID: e72f51cfd2db
Revises: None
Create Date: 2026-10-08 16:08:50.566963

"""

from collections.abc import Sequence

import pgvector.sqlalchemy
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e72f51cfd2db"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Ensure authoritative PostgreSQL extensions are present
    op.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp";')
    op.execute('CREATE EXTENSION IF NOT EXISTS "pgcrypto";')
    op.execute('CREATE EXTENSION IF NOT EXISTS "vector";')

    op.create_table(
        "craft_traditions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("origin_region", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index(op.f("ix_craft_traditions_code"), "craft_traditions", ["code"], unique=True)
    op.create_table(
        "embedding_models",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("model_name", sa.String(length=200), nullable=False),
        sa.Column("provider", sa.String(length=100), nullable=False),
        sa.Column("dimension", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "dimension", name="uq_embedding_models_id_dimension"),
        sa.UniqueConstraint("model_name"),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("username", sa.String(length=100), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=50), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)
    op.create_index(op.f("ix_users_username"), "users", ["username"], unique=True)
    op.create_table(
        "artisan_profiles",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("tradition_id", sa.UUID(), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=False),
        sa.Column("vernacular_name", sa.String(length=255), nullable=True),
        sa.Column("workshop_name", sa.String(length=255), nullable=True),
        sa.Column("geographic_cluster", sa.String(length=200), nullable=True),
        sa.Column("years_of_experience", sa.Integer(), nullable=True),
        sa.Column("biography", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tradition_id"], ["craft_traditions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_table(
        "governance_audit_log",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("actor_id", sa.UUID(), nullable=True),
        sa.Column("action_type", sa.String(length=100), nullable=False),
        sa.Column("resource_type", sa.String(length=100), nullable=False),
        sa.Column("resource_id", sa.UUID(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("correlation_id", sa.String(length=100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_governance_audit_log_action_type"),
        "governance_audit_log",
        ["action_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_governance_audit_log_correlation_id"),
        "governance_audit_log",
        ["correlation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_governance_audit_log_resource_id"),
        "governance_audit_log",
        ["resource_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_governance_audit_log_resource_type"),
        "governance_audit_log",
        ["resource_type"],
        unique=False,
    )
    op.create_table(
        "materials",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tradition_id", sa.UUID(), nullable=False),
        sa.Column("name_original", sa.String(length=200), nullable=False),
        sa.Column("name_normalized_en", sa.String(length=200), nullable=False),
        sa.Column("material_type", sa.String(length=100), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tradition_id"], ["craft_traditions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "tools",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tradition_id", sa.UUID(), nullable=False),
        sa.Column("name_original", sa.String(length=200), nullable=False),
        sa.Column("name_normalized_en", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tradition_id"], ["craft_traditions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "claim_lineages",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tradition_id", sa.UUID(), nullable=False),
        sa.Column("created_by_artisan_id", sa.UUID(), nullable=False),
        sa.Column("topic_code", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_artisan_id"], ["artisan_profiles.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["tradition_id"], ["craft_traditions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_claim_lineages_topic_code"), "claim_lineages", ["topic_code"], unique=False
    )
    op.create_table(
        "master_media_assets",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("artisan_id", sa.UUID(), nullable=False),
        sa.Column("tradition_id", sa.UUID(), nullable=False),
        sa.Column("sha256_checksum", sa.String(length=64), nullable=False),
        sa.Column("s3_key", sa.String(length=1024), nullable=False),
        sa.Column("filename", sa.String(length=512), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("media_type", sa.String(length=50), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["artisan_id"], ["artisan_profiles.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["tradition_id"], ["craft_traditions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("s3_key"),
        sa.UniqueConstraint("sha256_checksum", "artisan_id", name="uq_media_sha256_artisan"),
    )
    op.create_index(
        op.f("ix_master_media_assets_sha256_checksum"),
        "master_media_assets",
        ["sha256_checksum"],
        unique=False,
    )
    op.create_table(
        "material_usages",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("material_id", sa.UUID(), nullable=False),
        sa.Column("tool_id", sa.UUID(), nullable=True),
        sa.Column("context_description", sa.Text(), nullable=False),
        sa.Column("proportions_or_preparation", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["material_id"], ["materials.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["tool_id"], ["tools.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "tool_usages",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tool_id", sa.UUID(), nullable=False),
        sa.Column("material_id", sa.UUID(), nullable=True),
        sa.Column("context_description", sa.Text(), nullable=False),
        sa.Column("technique_or_handling", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tool_id"], ["tools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["material_id"], ["materials.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "knowledge_claims",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("lineage_id", sa.UUID(), nullable=False),
        sa.Column("artisan_id", sa.UUID(), nullable=False),
        sa.Column("tradition_id", sa.UUID(), nullable=False),
        sa.Column("claim_type", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("assertion_original", sa.Text(), nullable=False),
        sa.Column("assertion_normalized_en", sa.Text(), nullable=False),
        sa.Column("language_code", sa.String(length=10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["artisan_id"], ["artisan_profiles.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["lineage_id"], ["claim_lineages.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["tradition_id"], ["craft_traditions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "media_segments",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("master_media_id", sa.UUID(), nullable=False),
        sa.Column("start_ms", sa.Integer(), nullable=False),
        sa.Column("end_ms", sa.Integer(), nullable=False),
        sa.Column("segment_label", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("end_ms >= start_ms", name="chk_segment_end_ge_start"),
        sa.CheckConstraint("start_ms >= 0", name="chk_segment_start_ms_non_negative"),
        sa.ForeignKeyConstraint(
            ["master_media_id"], ["master_media_assets.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "master_media_id", name="uq_media_segments_id_master_media"),
    )
    op.create_table(
        "claim_embeddings_1024",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("claim_id", sa.UUID(), nullable=False),
        sa.Column("model_id", sa.UUID(), nullable=False),
        sa.Column("expected_dimensions", sa.Integer(), nullable=False),
        sa.Column("embedding", pgvector.sqlalchemy.vector.VECTOR(dim=1024), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("expected_dimensions = 1024", name="chk_emb_1024_dimensions"),
        sa.ForeignKeyConstraint(["claim_id"], ["knowledge_claims.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["model_id", "expected_dimensions"],
            ["embedding_models.id", "embedding_models.dimension"],
            name="fk_emb_1024_model_composite",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("claim_id", "model_id", name="uq_emb_1024_claim_model"),
    )
    op.create_table(
        "claim_embeddings_1536",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("claim_id", sa.UUID(), nullable=False),
        sa.Column("model_id", sa.UUID(), nullable=False),
        sa.Column("expected_dimensions", sa.Integer(), nullable=False),
        sa.Column("embedding", pgvector.sqlalchemy.vector.VECTOR(dim=1536), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("expected_dimensions = 1536", name="chk_emb_1536_dimensions"),
        sa.ForeignKeyConstraint(["claim_id"], ["knowledge_claims.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["model_id", "expected_dimensions"],
            ["embedding_models.id", "embedding_models.dimension"],
            name="fk_emb_1536_model_composite",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("claim_id", "model_id", name="uq_emb_1536_claim_model"),
    )
    op.create_table(
        "claim_relationships",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("source_claim_id", sa.UUID(), nullable=False),
        sa.Column("target_claim_id", sa.UUID(), nullable=False),
        sa.Column("relationship_type", sa.String(length=50), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("source_claim_id != target_claim_id", name="chk_no_self_relationship"),
        sa.ForeignKeyConstraint(["source_claim_id"], ["knowledge_claims.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["target_claim_id"], ["knowledge_claims.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_claim_id",
            "target_claim_id",
            "relationship_type",
            name="uq_claim_relationship_edge",
        ),
    )
    op.create_table(
        "claim_versions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("claim_id", sa.UUID(), nullable=False),
        sa.Column("lineage_id", sa.UUID(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("is_latest_version", sa.Boolean(), nullable=False),
        sa.Column("is_current_approved_version", sa.Boolean(), nullable=False),
        sa.Column("assertion_snapshot", sa.Text(), nullable=False),
        sa.Column("change_summary", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["claim_id"], ["knowledge_claims.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["lineage_id"], ["claim_lineages.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("claim_id", "version_number", name="uq_claim_versions_claim_version"),
    )
    op.create_index(
        "uq_claim_lineage_latest_version",
        "claim_versions",
        ["lineage_id"],
        unique=True,
        postgresql_where=sa.text("is_latest_version = TRUE"),
    )
    op.create_index(
        "uq_claim_lineage_current_approved",
        "claim_versions",
        ["lineage_id"],
        unique=True,
        postgresql_where=sa.text("is_current_approved_version = TRUE"),
    )
    op.create_table(
        "consent_deeds",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("artisan_id", sa.UUID(), nullable=False),
        sa.Column("media_asset_id", sa.UUID(), nullable=True),
        sa.Column("claim_id", sa.UUID(), nullable=True),
        sa.Column("access_scope", sa.String(length=50), nullable=False),
        sa.Column("usage_rights", sa.String(length=50), nullable=False),
        sa.Column("allows_ai_processing", sa.Boolean(), nullable=False),
        sa.Column("allows_evaluation_use", sa.Boolean(), nullable=False),
        sa.Column("terms_text", sa.Text(), nullable=True),
        sa.Column("is_revoked", sa.Boolean(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["artisan_id"], ["artisan_profiles.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["claim_id"], ["knowledge_claims.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["media_asset_id"], ["master_media_assets.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "keyframes",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("master_media_id", sa.UUID(), nullable=False),
        sa.Column("media_segment_id", sa.UUID(), nullable=True),
        sa.Column("timestamp_ms", sa.Integer(), nullable=True),
        sa.Column("s3_key", sa.String(length=1024), nullable=False),
        sa.Column("box_x", sa.Float(), nullable=True),
        sa.Column("box_y", sa.Float(), nullable=True),
        sa.Column("box_w", sa.Float(), nullable=True),
        sa.Column("box_h", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["master_media_id"], ["master_media_assets.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["media_segment_id"], ["media_segments.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "master_media_id", name="uq_keyframes_id_master_media"),
    )
    op.create_table(
        "review_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("claim_id", sa.UUID(), nullable=False),
        sa.Column("reviewer_id", sa.UUID(), nullable=False),
        sa.Column("reviewer_role", sa.String(length=50), nullable=False),
        sa.Column("action", sa.String(length=50), nullable=False),
        sa.Column("commentary", sa.Text(), nullable=True),
        sa.Column("previous_status", sa.String(length=50), nullable=False),
        sa.Column("new_status", sa.String(length=50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["claim_id"], ["knowledge_claims.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "transcripts",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("master_media_id", sa.UUID(), nullable=False),
        sa.Column("media_segment_id", sa.UUID(), nullable=True),
        sa.Column("start_ms", sa.Integer(), nullable=True),
        sa.Column("end_ms", sa.Integer(), nullable=True),
        sa.Column("text_vernacular", sa.Text(), nullable=False),
        sa.Column("text_english", sa.Text(), nullable=True),
        sa.Column("language_code", sa.String(length=10), nullable=False),
        sa.Column("is_verified", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["master_media_id"], ["master_media_assets.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["media_segment_id"], ["media_segments.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "master_media_id", name="uq_transcripts_id_master_media"),
    )
    op.create_table(
        "claim_evidence_anchors",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("claim_id", sa.UUID(), nullable=False),
        sa.Column("master_media_id", sa.UUID(), nullable=False),
        sa.Column("media_segment_id", sa.UUID(), nullable=True),
        sa.Column("transcript_id", sa.UUID(), nullable=True),
        sa.Column("keyframe_id", sa.UUID(), nullable=True),
        sa.Column("confidence_score", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "media_segment_id IS NOT NULL OR transcript_id IS NOT NULL OR keyframe_id IS NOT NULL",
            name="chk_anchor_at_least_one_target",
        ),
        sa.ForeignKeyConstraint(["claim_id"], ["knowledge_claims.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["keyframe_id", "master_media_id"],
            ["keyframes.id", "keyframes.master_media_id"],
            name="fk_anchor_keyframe_composite",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["master_media_id"], ["master_media_assets.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["media_segment_id", "master_media_id"],
            ["media_segments.id", "media_segments.master_media_id"],
            name="fk_anchor_media_segment_composite",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["transcript_id", "master_media_id"],
            ["transcripts.id", "transcripts.master_media_id"],
            name="fk_anchor_transcript_composite",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    # ### end Alembic commands ###


def downgrade() -> None:
    """Downgrade schema."""
    # ### commands auto generated by Alembic - please adjust! ###
    op.drop_table("claim_evidence_anchors")
    op.drop_table("transcripts")
    op.drop_table("review_events")
    op.drop_table("keyframes")
    op.drop_table("consent_deeds")
    op.drop_index(
        "uq_claim_lineage_latest_version",
        table_name="claim_versions",
        postgresql_where=sa.text("is_latest_version = TRUE"),
        if_exists=True,
    )
    op.drop_index(
        "uq_claim_lineage_current_approved",
        table_name="claim_versions",
        postgresql_where=sa.text("is_current_approved_version = TRUE"),
        if_exists=True,
    )
    op.drop_table("claim_versions")
    op.drop_table("claim_relationships")
    op.drop_table("claim_embeddings_1536")
    op.drop_table("claim_embeddings_1024")
    op.drop_table("media_segments")
    op.drop_table("knowledge_claims")
    op.drop_table("tool_usages", if_exists=True)
    op.drop_table("material_usages")
    op.drop_index(op.f("ix_master_media_assets_sha256_checksum"), table_name="master_media_assets")
    op.drop_table("master_media_assets")
    op.drop_index(op.f("ix_claim_lineages_topic_code"), table_name="claim_lineages")
    op.drop_table("claim_lineages")
    op.drop_table("tools")
    op.drop_table("materials")
    op.drop_index(op.f("ix_governance_audit_log_resource_type"), table_name="governance_audit_log")
    op.drop_index(op.f("ix_governance_audit_log_resource_id"), table_name="governance_audit_log")
    op.drop_index(op.f("ix_governance_audit_log_correlation_id"), table_name="governance_audit_log")
    op.drop_index(op.f("ix_governance_audit_log_action_type"), table_name="governance_audit_log")
    op.drop_table("governance_audit_log")
    op.drop_table("artisan_profiles")
    op.drop_index(op.f("ix_users_username"), table_name="users")
    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_table("users")
    op.drop_table("embedding_models")
    op.drop_index(op.f("ix_craft_traditions_code"), table_name="craft_traditions")
    op.drop_table("craft_traditions")
    # ### end Alembic commands ###
