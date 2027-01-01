"""lesson_manual_rag_schema

Revision ID: f2c4b8a1d0e9
Revises: e72f51cfd2db
Create Date: 2026-10-22 12:40:00.000000

Adds:
- lessons: Artisan visual craft lessons supporting vault media or external video links.
- lesson_manuals: Versioned instructional PDF manuals with processing state and active flags.
- lesson_manual_chunks: Page-aware text chunks with 1024-dim pgvector embeddings and composite integrity constraints.
- RLS policies and PostgREST permissions matching zero-bypass defense-in-depth posture.
"""

from collections.abc import Sequence

import pgvector.sqlalchemy
import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f2c4b8a1d0e9"
down_revision: str | Sequence[str] | None = "e72f51cfd2db"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade database schema with lessons, manuals, and page-aware chunks."""
    # 1. Create lessons table
    op.create_table(
        "lessons",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("artisan_id", sa.UUID(), nullable=False),
        sa.Column("tradition_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("slug", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "difficulty_level", sa.String(length=50), nullable=False, server_default="BEGINNER"
        ),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="DRAFT"),
        sa.Column("video_media_id", sa.UUID(), nullable=True),
        sa.Column("video_external_url", sa.String(length=1024), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["artisan_id"], ["artisan_profiles.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["tradition_id"], ["craft_traditions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["video_media_id"], ["master_media_assets.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug", name="uq_lessons_slug"),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'PUBLISHED', 'ARCHIVED')",
            name="chk_lessons_status",
        ),
        sa.CheckConstraint(
            "difficulty_level IN ('BEGINNER', 'INTERMEDIATE', 'ADVANCED')",
            name="chk_lessons_difficulty",
        ),
        sa.CheckConstraint(
            "status = 'DRAFT' OR video_media_id IS NOT NULL OR video_external_url IS NOT NULL",
            name="chk_lessons_video_source",
        ),
    )
    op.create_index(op.f("ix_lessons_artisan_id"), "lessons", ["artisan_id"], unique=False)
    op.create_index(op.f("ix_lessons_tradition_id"), "lessons", ["tradition_id"], unique=False)
    op.create_index(op.f("ix_lessons_status"), "lessons", ["status"], unique=False)

    # 2. Create lesson_manuals table
    op.create_table(
        "lesson_manuals",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("lesson_id", sa.UUID(), nullable=False),
        sa.Column("media_asset_id", sa.UUID(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="PROCESSING"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("total_pages", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("pages_with_text", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_chunks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_characters", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_scanned_only", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("processing_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["lesson_id"], ["lessons.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["media_asset_id"], ["master_media_assets.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("lesson_id", "version_number", name="uq_lesson_manual_version"),
        sa.UniqueConstraint("id", "lesson_id", name="uq_lesson_manuals_id_lesson_id"),
        sa.CheckConstraint(
            "status IN ('PROCESSING', 'READY', 'PUBLISHED', 'SUPERSEDED', 'FAILED')",
            name="chk_manual_status",
        ),
        sa.CheckConstraint("version_number >= 1", name="chk_manual_version_positive"),
        sa.CheckConstraint(
            "is_active = FALSE OR status = 'PUBLISHED'",
            name="chk_manual_active_published",
        ),
        sa.CheckConstraint("total_pages >= 0", name="chk_manual_pages_non_negative"),
        sa.CheckConstraint("total_chunks >= 0", name="chk_manual_chunks_non_negative"),
    )
    op.create_index(
        op.f("ix_lesson_manuals_lesson_id"), "lesson_manuals", ["lesson_id"], unique=False
    )
    op.create_index(
        op.f("ix_lesson_manuals_media_asset_id"), "lesson_manuals", ["media_asset_id"], unique=False
    )
    op.create_index(op.f("ix_lesson_manuals_status"), "lesson_manuals", ["status"], unique=False)
    op.create_index(
        "uq_lesson_active_manual",
        "lesson_manuals",
        ["lesson_id"],
        unique=True,
        postgresql_where=sa.text("is_active = TRUE"),
    )

    # 3. Create lesson_manual_chunks table
    op.create_table(
        "lesson_manual_chunks",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("lesson_id", sa.UUID(), nullable=False),
        sa.Column("manual_id", sa.UUID(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("char_count", sa.Integer(), nullable=False),
        sa.Column("word_count", sa.Integer(), nullable=False),
        sa.Column("model_id", sa.UUID(), nullable=False),
        sa.Column("expected_dimensions", sa.Integer(), nullable=False, server_default="1024"),
        sa.Column("embedding", pgvector.sqlalchemy.vector.VECTOR(dim=1024), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["manual_id", "lesson_id"],
            ["lesson_manuals.id", "lesson_manuals.lesson_id"],
            name="fk_manual_chunk_manual_lesson_composite",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["model_id", "expected_dimensions"],
            ["embedding_models.id", "embedding_models.dimension"],
            name="fk_manual_chunk_embedding_model_composite",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("manual_id", "chunk_index", name="uq_manual_chunk_sequence"),
        sa.CheckConstraint("expected_dimensions = 1024", name="chk_manual_chunk_dimensions"),
        sa.CheckConstraint("page_number >= 1", name="chk_manual_chunk_page_positive"),
        sa.CheckConstraint("chunk_index >= 0", name="chk_manual_chunk_index_non_negative"),
    )
    op.create_index(
        "ix_manual_chunks_lookup",
        "lesson_manual_chunks",
        ["lesson_id", "manual_id", "page_number"],
        unique=False,
    )
    op.create_index(
        "ix_manual_chunks_embedding_hnsw",
        "lesson_manual_chunks",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
        postgresql_with={"m": 16, "ef_construction": 64},
    )

    # 4. Supabase Defense-in-Depth RLS
    op.execute("ALTER TABLE public.lessons ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE public.lesson_manuals ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE public.lesson_manual_chunks ENABLE ROW LEVEL SECURITY;")
    op.execute("""
    DO $$
    BEGIN
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
            REVOKE ALL ON TABLE public.lessons FROM anon;
            REVOKE ALL ON TABLE public.lesson_manuals FROM anon;
            REVOKE ALL ON TABLE public.lesson_manual_chunks FROM anon;
        END IF;
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
            REVOKE ALL ON TABLE public.lessons FROM authenticated;
            REVOKE ALL ON TABLE public.lesson_manuals FROM authenticated;
            REVOKE ALL ON TABLE public.lesson_manual_chunks FROM authenticated;
        END IF;
    END $$;
    """)


def downgrade() -> None:
    """Downgrade schema removing lesson RAG tables."""
    op.drop_index(
        "ix_manual_chunks_embedding_hnsw",
        table_name="lesson_manual_chunks",
        postgresql_using="hnsw",
    )
    op.drop_index("ix_manual_chunks_lookup", table_name="lesson_manual_chunks")
    op.drop_table("lesson_manual_chunks")

    op.drop_index(
        "uq_lesson_active_manual",
        table_name="lesson_manuals",
        postgresql_where=sa.text("is_active = TRUE"),
    )
    op.drop_index(op.f("ix_lesson_manuals_status"), table_name="lesson_manuals")
    op.drop_index(op.f("ix_lesson_manuals_media_asset_id"), table_name="lesson_manuals")
    op.drop_index(op.f("ix_lesson_manuals_lesson_id"), table_name="lesson_manuals")
    op.drop_table("lesson_manuals")

    op.drop_index(op.f("ix_lessons_status"), table_name="lessons")
    op.drop_index(op.f("ix_lessons_tradition_id"), table_name="lessons")
    op.drop_index(op.f("ix_lessons_artisan_id"), table_name="lessons")
    op.drop_table("lessons")
