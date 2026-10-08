"""Dimension-constrained vector embedding registry and storage persistence models."""

import uuid

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, generate_uuid7


class EmbeddingModel(Base, TimestampMixin):
    """Registry entity for approved embedding models and dimensionalities."""

    __tablename__ = "embedding_models"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    model_name: Mapped[str] = mapped_column(
        String(200),
        unique=True,
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    dimension: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint(
            "id",
            "dimension",
            name="uq_embedding_models_id_dimension",
        ),
    )


class ClaimEmbedding1024(Base, TimestampMixin):
    """Vector storage for 1024-dimensional claim embeddings."""

    __tablename__ = "claim_embeddings_1024"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    claim_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_claims.id", ondelete="RESTRICT"),
        nullable=False,
    )
    model_id: Mapped[uuid.UUID] = mapped_column(
        nullable=False,
    )
    expected_dimensions: Mapped[int] = mapped_column(
        Integer,
        default=1024,
        nullable=False,
    )
    embedding: Mapped[list[float]] = mapped_column(
        Vector(1024),
        nullable=False,
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["model_id", "expected_dimensions"],
            ["embedding_models.id", "embedding_models.dimension"],
            name="fk_emb_1024_model_composite",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "expected_dimensions = 1024",
            name="chk_emb_1024_dimensions",
        ),
        UniqueConstraint(
            "claim_id",
            "model_id",
            name="uq_emb_1024_claim_model",
        ),
    )


class ClaimEmbedding1536(Base, TimestampMixin):
    """Vector storage for 1536-dimensional claim embeddings."""

    __tablename__ = "claim_embeddings_1536"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    claim_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_claims.id", ondelete="RESTRICT"),
        nullable=False,
    )
    model_id: Mapped[uuid.UUID] = mapped_column(
        nullable=False,
    )
    expected_dimensions: Mapped[int] = mapped_column(
        Integer,
        default=1536,
        nullable=False,
    )
    embedding: Mapped[list[float]] = mapped_column(
        Vector(1536),
        nullable=False,
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["model_id", "expected_dimensions"],
            ["embedding_models.id", "embedding_models.dimension"],
            name="fk_emb_1536_model_composite",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "expected_dimensions = 1536",
            name="chk_emb_1536_dimensions",
        ),
        UniqueConstraint(
            "claim_id",
            "model_id",
            name="uq_emb_1536_claim_model",
        ),
    )
