"""Repository for Embedding Models and Dimension-Constrained Claim Vector Embeddings.

Translates between SQLAlchemy ORM persistence models and pure domain entities.
Manages:
- embedding_models registry
- claim_embeddings_1024 (1024-dim pgvector)
- claim_embeddings_1536 (1536-dim pgvector)
"""

import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import generate_uuid7, utc_now
from app.db.models.embedding import (
    ClaimEmbedding1024 as ClaimEmbedding1024ORM,
)
from app.db.models.embedding import (
    ClaimEmbedding1536 as ClaimEmbedding1536ORM,
)
from app.db.models.embedding import (
    EmbeddingModel as EmbeddingModelORM,
)
from app.db.models.knowledge import KnowledgeClaim as KnowledgeClaimORM
from app.domain.embeddings import (
    ClaimEmbedding,
    EmbeddingModel,
)


def _to_domain_model(orm: EmbeddingModelORM) -> EmbeddingModel:
    return EmbeddingModel(
        id=orm.id,
        model_name=orm.model_name,
        provider=orm.provider,
        dimension=orm.dimension,
        is_active=orm.is_active,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _to_domain_embedding(
    orm: ClaimEmbedding1024ORM | ClaimEmbedding1536ORM, dimension: int
) -> ClaimEmbedding:
    raw_vec = orm.embedding
    vec_list: list[float] = (
        [float(x) for x in raw_vec] if hasattr(raw_vec, "__iter__") else list(raw_vec)
    )
    return ClaimEmbedding(
        id=orm.id,
        claim_id=orm.claim_id,
        model_id=orm.model_id,
        dimension=dimension,
        embedding=vec_list,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


class EmbeddingRepository:
    """Async repository for Embedding Models and Vector Storage."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_or_create_model(
        self,
        model_name: str,
        provider: str,
        dimension: int,
        is_active: bool = True,
        model_id: uuid.UUID | None = None,
    ) -> EmbeddingModel:
        """Fetch an existing embedding model by unique model_name or create it."""
        stmt = select(EmbeddingModelORM).where(EmbeddingModelORM.model_name == model_name)
        result = await self._session.execute(stmt)
        existing = result.scalar_one_or_none()
        if existing is not None:
            return _to_domain_model(existing)

        orm = EmbeddingModelORM(
            id=model_id or generate_uuid7(),
            model_name=model_name,
            provider=provider,
            dimension=dimension,
            is_active=is_active,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_model(orm)

    async def get_model_by_name(self, model_name: str) -> EmbeddingModel | None:
        """Fetch an active or inactive embedding model by model_name."""
        stmt = select(EmbeddingModelORM).where(EmbeddingModelORM.model_name == model_name)
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_model(orm) if orm else None

    async def get_model(self, model_id: uuid.UUID) -> EmbeddingModel | None:
        """Fetch an embedding model by primary key."""
        stmt = select(EmbeddingModelORM).where(EmbeddingModelORM.id == model_id)
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_model(orm) if orm else None

    async def list_active_models(self) -> list[EmbeddingModel]:
        """List all active registered embedding models."""
        stmt = (
            select(EmbeddingModelORM)
            .where(EmbeddingModelORM.is_active == True)  # noqa: E712
            .order_by(EmbeddingModelORM.created_at.asc())
        )
        result = await self._session.execute(stmt)
        return [_to_domain_model(row) for row in result.scalars().all()]

    async def get_active_model(self, dimension: int | None = None) -> EmbeddingModel | None:
        """Fetch an active embedding model optionally matching the required dimension."""
        stmt = select(EmbeddingModelORM).where(EmbeddingModelORM.is_active == True)  # noqa: E712
        if dimension is not None:
            stmt = stmt.where(EmbeddingModelORM.dimension == dimension)
        stmt = stmt.order_by(EmbeddingModelORM.created_at.asc())
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_model(orm) if orm else None

    async def upsert_claim_embedding(
        self,
        claim_id: uuid.UUID,
        model_id: uuid.UUID,
        dimension: int,
        embedding: list[float],
        embedding_id: uuid.UUID | None = None,
    ) -> ClaimEmbedding:
        """Upsert a vector embedding into the dimension-specific table (1024 or 1536)."""
        if dimension == 1024:
            stmt = select(ClaimEmbedding1024ORM).where(
                ClaimEmbedding1024ORM.claim_id == claim_id,
                ClaimEmbedding1024ORM.model_id == model_id,
            )
            result = await self._session.execute(stmt)
            existing_1024 = result.scalar_one_or_none()
            if existing_1024 is not None:
                existing_1024.embedding = embedding
                existing_1024.updated_at = utc_now()
                await self._session.flush()
                return _to_domain_embedding(existing_1024, 1024)

            orm_1024 = ClaimEmbedding1024ORM(
                id=embedding_id or generate_uuid7(),
                claim_id=claim_id,
                model_id=model_id,
                expected_dimensions=1024,
                embedding=embedding,
            )
            self._session.add(orm_1024)
            await self._session.flush()
            return _to_domain_embedding(orm_1024, 1024)

        elif dimension == 1536:
            stmt_1536_select = select(ClaimEmbedding1536ORM).where(
                ClaimEmbedding1536ORM.claim_id == claim_id,
                ClaimEmbedding1536ORM.model_id == model_id,
            )
            result = await self._session.execute(stmt_1536_select)
            existing_1536 = result.scalar_one_or_none()
            if existing_1536 is not None:
                existing_1536.embedding = embedding
                existing_1536.updated_at = utc_now()
                await self._session.flush()
                return _to_domain_embedding(existing_1536, 1536)

            orm_1536 = ClaimEmbedding1536ORM(
                id=embedding_id or generate_uuid7(),
                claim_id=claim_id,
                model_id=model_id,
                expected_dimensions=1536,
                embedding=embedding,
            )
            self._session.add(orm_1536)
            await self._session.flush()
            return _to_domain_embedding(orm_1536, 1536)

        else:
            raise ValueError(
                f"Unsupported embedding dimension {dimension}; locked schema supports 1024 or 1536."
            )

    async def get_claim_embedding(
        self,
        claim_id: uuid.UUID,
        model_id: uuid.UUID,
        dimension: int = 1024,
    ) -> ClaimEmbedding | None:
        """Fetch a specific claim embedding by claim_id and model_id."""
        if dimension == 1024:
            stmt_1024 = select(ClaimEmbedding1024ORM).where(
                ClaimEmbedding1024ORM.claim_id == claim_id,
                ClaimEmbedding1024ORM.model_id == model_id,
            )
            res_1024 = await self._session.execute(stmt_1024)
            orm_1024 = res_1024.scalar_one_or_none()
            return _to_domain_embedding(orm_1024, 1024) if orm_1024 else None
        elif dimension == 1536:
            stmt_1536 = select(ClaimEmbedding1536ORM).where(
                ClaimEmbedding1536ORM.claim_id == claim_id,
                ClaimEmbedding1536ORM.model_id == model_id,
            )
            res_1536 = await self._session.execute(stmt_1536)
            orm_1536 = res_1536.scalar_one_or_none()
            return _to_domain_embedding(orm_1536, 1536) if orm_1536 else None
        return None

    async def delete_claim_embeddings(
        self,
        claim_id: uuid.UUID,
        model_id: uuid.UUID | None = None,
    ) -> int:
        """Delete embeddings for a claim across 1024 and 1536 tables.

        Returns total count of deleted embedding rows.
        """
        deleted_count = 0

        # Delete from 1024
        stmt_1024 = delete(ClaimEmbedding1024ORM).where(ClaimEmbedding1024ORM.claim_id == claim_id)
        if model_id is not None:
            stmt_1024 = stmt_1024.where(ClaimEmbedding1024ORM.model_id == model_id)
        res_1024 = await self._session.execute(stmt_1024)
        deleted_count += int(getattr(res_1024, "rowcount", 0) or 0)

        # Delete from 1536
        stmt_1536 = delete(ClaimEmbedding1536ORM).where(ClaimEmbedding1536ORM.claim_id == claim_id)
        if model_id is not None:
            stmt_1536 = stmt_1536.where(ClaimEmbedding1536ORM.model_id == model_id)
        res_1536 = await self._session.execute(stmt_1536)
        deleted_count += int(getattr(res_1536, "rowcount", 0) or 0)

        await self._session.flush()
        return deleted_count

    async def delete_artisan_embeddings(self, artisan_id: uuid.UUID) -> int:
        """Purge all vector embeddings for an artisan across 1024 and 1536 tables.

        Enforces sovereign consent revocation invariant: revoking consent purges derived vectors.
        """
        claim_subquery = select(KnowledgeClaimORM.id).where(
            KnowledgeClaimORM.artisan_id == artisan_id
        )

        stmt_1024 = delete(ClaimEmbedding1024ORM).where(
            ClaimEmbedding1024ORM.claim_id.in_(claim_subquery)
        )
        res_1024 = await self._session.execute(stmt_1024)
        deleted_count = int(getattr(res_1024, "rowcount", 0) or 0)

        stmt_1536 = delete(ClaimEmbedding1536ORM).where(
            ClaimEmbedding1536ORM.claim_id.in_(claim_subquery)
        )
        res_1536 = await self._session.execute(stmt_1536)
        deleted_count += int(getattr(res_1536, "rowcount", 0) or 0)

        await self._session.flush()
        return deleted_count

    async def count_claim_embeddings(
        self,
        model_id: uuid.UUID | None = None,
        dimension: int = 1024,
    ) -> int:
        """Count existing claim embeddings for a specific dimension and optional model_id."""
        if dimension == 1024:
            stmt = select(func.count(ClaimEmbedding1024ORM.id))
            if model_id is not None:
                stmt = stmt.where(ClaimEmbedding1024ORM.model_id == model_id)
            res = await self._session.execute(stmt)
            return int(res.scalar() or 0)
        elif dimension == 1536:
            stmt = select(func.count(ClaimEmbedding1536ORM.id))
            if model_id is not None:
                stmt = stmt.where(ClaimEmbedding1536ORM.model_id == model_id)
            res = await self._session.execute(stmt)
            return int(res.scalar() or 0)
        return 0

    async def find_similar_claims(
        self,
        query_vector: list[float],
        model_id: uuid.UUID,
        dimension: int = 1024,
        limit: int = 10,
        min_similarity: float = 0.0,
    ) -> list[tuple[uuid.UUID, float]]:
        """Execute pgvector cosine distance scan to find similar claims.

        Returns list of (claim_id, cosine_similarity) tuples ordered by similarity descending.
        Cosine similarity = 1.0 - cosine_distance.
        """
        if dimension == 1024:
            dist_col = ClaimEmbedding1024ORM.embedding.cosine_distance(query_vector)
            stmt = (
                select(ClaimEmbedding1024ORM.claim_id, dist_col)
                .where(ClaimEmbedding1024ORM.model_id == model_id)
                .order_by(dist_col.asc(), ClaimEmbedding1024ORM.claim_id.asc())
                .limit(limit)
            )
            res = await self._session.execute(stmt)
            matches: list[tuple[uuid.UUID, float]] = []
            for claim_id, dist in res.all():
                sim = 1.0 - float(dist)
                if sim >= min_similarity:
                    matches.append((claim_id, sim))
            return matches
        elif dimension == 1536:
            dist_col = ClaimEmbedding1536ORM.embedding.cosine_distance(query_vector)
            stmt = (
                select(ClaimEmbedding1536ORM.claim_id, dist_col)
                .where(ClaimEmbedding1536ORM.model_id == model_id)
                .order_by(dist_col.asc(), ClaimEmbedding1536ORM.claim_id.asc())
                .limit(limit)
            )
            res = await self._session.execute(stmt)
            matches_1536: list[tuple[uuid.UUID, float]] = []
            for claim_id, dist in res.all():
                sim = 1.0 - float(dist)
                if sim >= min_similarity:
                    matches_1536.append((claim_id, sim))
            return matches_1536
        return []
