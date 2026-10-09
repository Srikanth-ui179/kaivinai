"""Evidence and Media Repository for Master Assets, Segments, Keyframes, and Transcripts.

Translates between SQLAlchemy ORM persistence models and pure domain entities.
"""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.knowledge import ClaimEvidenceAnchor as ClaimEvidenceAnchorORM
from app.db.models.media import (
    Keyframe as KeyframeORM,
)
from app.db.models.media import (
    MasterMediaAsset as MasterMediaAssetORM,
)
from app.db.models.media import (
    MediaSegment as MediaSegmentORM,
)
from app.db.models.media import (
    Transcript as TranscriptORM,
)
from app.domain.base import generate_uuid7
from app.domain.evidence import (
    ClaimEvidenceAnchor,
    Keyframe,
    MasterMediaAsset,
    MediaSegment,
    MediaType,
    TranscriptSpan,
)


def _to_domain_master_media(orm: MasterMediaAssetORM) -> MasterMediaAsset:
    return MasterMediaAsset(
        id=orm.id,
        artisan_id=orm.artisan_id,
        tradition_id=orm.tradition_id,
        sha256_checksum=orm.sha256_checksum,
        s3_key=orm.s3_key,
        filename=orm.filename,
        mime_type=orm.mime_type,
        file_size_bytes=orm.file_size_bytes,
        media_type=MediaType(orm.media_type),
        duration_ms=orm.duration_ms,
        width=orm.width,
        height=orm.height,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _to_domain_segment(orm: MediaSegmentORM) -> MediaSegment:
    return MediaSegment(
        id=orm.id,
        master_media_id=orm.master_media_id,
        start_ms=orm.start_ms,
        end_ms=orm.end_ms,
        segment_label=orm.segment_label,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _to_domain_transcript(orm: TranscriptORM) -> TranscriptSpan:
    return TranscriptSpan(
        id=orm.id,
        master_media_id=orm.master_media_id,
        media_segment_id=orm.media_segment_id,
        start_ms=orm.start_ms,
        end_ms=orm.end_ms,
        text_vernacular=orm.text_vernacular,
        text_english=orm.text_english,
        language_code=orm.language_code,
        is_verified=orm.is_verified,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _to_domain_keyframe(orm: KeyframeORM) -> Keyframe:
    return Keyframe(
        id=orm.id,
        master_media_id=orm.master_media_id,
        media_segment_id=orm.media_segment_id,
        timestamp_ms=orm.timestamp_ms,
        s3_key=orm.s3_key,
        box_x=orm.box_x,
        box_y=orm.box_y,
        box_w=orm.box_w,
        box_h=orm.box_h,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _to_domain_anchor(orm: ClaimEvidenceAnchorORM) -> ClaimEvidenceAnchor:
    return ClaimEvidenceAnchor(
        id=orm.id,
        claim_id=orm.claim_id,
        master_media_id=orm.master_media_id,
        media_segment_id=orm.media_segment_id,
        transcript_id=orm.transcript_id,
        keyframe_id=orm.keyframe_id,
        confidence_score=orm.confidence_score,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


class EvidenceRepository:
    """Async repository for Master Media Assets, Segments, Transcripts, Keyframes, and Anchors."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_master_media(
        self,
        artisan_id: uuid.UUID,
        tradition_id: uuid.UUID,
        sha256_checksum: str,
        s3_key: str,
        filename: str,
        mime_type: str,
        file_size_bytes: int,
        media_type: MediaType,
        duration_ms: int | None = None,
        width: int | None = None,
        height: int | None = None,
        asset_id: uuid.UUID | None = None,
    ) -> MasterMediaAsset:
        """Register an immutable master media recording."""
        # Domain entity invariant validation
        domain_entity = MasterMediaAsset(
            id=asset_id or generate_uuid7(),
            artisan_id=artisan_id,
            tradition_id=tradition_id,
            sha256_checksum=sha256_checksum,
            s3_key=s3_key,
            filename=filename,
            mime_type=mime_type,
            file_size_bytes=file_size_bytes,
            media_type=media_type,
            duration_ms=duration_ms,
            width=width,
            height=height,
        )
        orm = MasterMediaAssetORM(
            id=domain_entity.id,
            artisan_id=artisan_id,
            tradition_id=tradition_id,
            sha256_checksum=domain_entity.sha256_checksum,
            s3_key=s3_key,
            filename=filename,
            mime_type=mime_type,
            file_size_bytes=file_size_bytes,
            media_type=media_type.value,
            duration_ms=duration_ms,
            width=width,
            height=height,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_master_media(orm)

    async def get_master_media(self, asset_id: uuid.UUID) -> MasterMediaAsset | None:
        """Fetch master media asset by primary key."""
        stmt = select(MasterMediaAssetORM).where(MasterMediaAssetORM.id == asset_id)
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_master_media(orm) if orm else None

    async def get_master_media_by_hash(
        self, sha256_checksum: str, artisan_id: uuid.UUID
    ) -> MasterMediaAsset | None:
        """Retrieve master media by content hash and artisan."""
        stmt = select(MasterMediaAssetORM).where(
            MasterMediaAssetORM.sha256_checksum == sha256_checksum.strip().lower(),
            MasterMediaAssetORM.artisan_id == artisan_id,
        )
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_master_media(orm) if orm else None

    async def create_segment(
        self,
        master_media_id: uuid.UUID,
        start_ms: int,
        end_ms: int,
        segment_label: str | None = None,
        segment_id: uuid.UUID | None = None,
    ) -> MediaSegment:
        """Persist a temporal slice bounded by start and end timestamps."""
        domain_entity = MediaSegment(
            id=segment_id or generate_uuid7(),
            master_media_id=master_media_id,
            start_ms=start_ms,
            end_ms=end_ms,
            segment_label=segment_label,
        )
        orm = MediaSegmentORM(
            id=domain_entity.id,
            master_media_id=master_media_id,
            start_ms=start_ms,
            end_ms=end_ms,
            segment_label=segment_label,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_segment(orm)

    async def get_segment(self, segment_id: uuid.UUID) -> MediaSegment | None:
        """Fetch media segment by ID."""
        stmt = select(MediaSegmentORM).where(MediaSegmentORM.id == segment_id)
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_segment(orm) if orm else None

    async def list_segments_by_media(self, master_media_id: uuid.UUID) -> list[MediaSegment]:
        """List all temporal segments for a given master recording."""
        stmt = (
            select(MediaSegmentORM)
            .where(MediaSegmentORM.master_media_id == master_media_id)
            .order_by(MediaSegmentORM.start_ms.asc())
        )
        result = await self._session.execute(stmt)
        return [_to_domain_segment(row) for row in result.scalars().all()]

    async def create_transcript(
        self,
        master_media_id: uuid.UUID,
        text_vernacular: str,
        language_code: str = "tam",
        media_segment_id: uuid.UUID | None = None,
        start_ms: int | None = None,
        end_ms: int | None = None,
        text_english: str | None = None,
        is_verified: bool = False,
        transcript_id: uuid.UUID | None = None,
    ) -> TranscriptSpan:
        """Create a transcript segment with vernacular speech and optional translation."""
        domain_entity = TranscriptSpan(
            id=transcript_id or generate_uuid7(),
            master_media_id=master_media_id,
            media_segment_id=media_segment_id,
            start_ms=start_ms,
            end_ms=end_ms,
            text_vernacular=text_vernacular,
            text_english=text_english,
            language_code=language_code,
            is_verified=is_verified,
        )
        orm = TranscriptORM(
            id=domain_entity.id,
            master_media_id=master_media_id,
            media_segment_id=media_segment_id,
            start_ms=start_ms,
            end_ms=end_ms,
            text_vernacular=text_vernacular,
            text_english=text_english,
            language_code=language_code,
            is_verified=is_verified,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_transcript(orm)

    async def get_transcript(self, transcript_id: uuid.UUID) -> TranscriptSpan | None:
        """Fetch transcript by ID."""
        stmt = select(TranscriptORM).where(TranscriptORM.id == transcript_id)
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_transcript(orm) if orm else None

    async def list_transcripts_by_media(self, master_media_id: uuid.UUID) -> list[TranscriptSpan]:
        """List all transcripts belonging to a master media recording."""
        stmt = (
            select(TranscriptORM)
            .where(TranscriptORM.master_media_id == master_media_id)
            .order_by(TranscriptORM.start_ms.asc().nulls_first())
        )
        result = await self._session.execute(stmt)
        return [_to_domain_transcript(row) for row in result.scalars().all()]

    async def create_keyframe(
        self,
        master_media_id: uuid.UUID,
        s3_key: str,
        media_segment_id: uuid.UUID | None = None,
        timestamp_ms: int | None = None,
        box_x: float | None = None,
        box_y: float | None = None,
        box_w: float | None = None,
        box_h: float | None = None,
        keyframe_id: uuid.UUID | None = None,
    ) -> Keyframe:
        """Persist a keyframe with normalized spatial bounding boxes."""
        domain_entity = Keyframe(
            id=keyframe_id or generate_uuid7(),
            master_media_id=master_media_id,
            media_segment_id=media_segment_id,
            timestamp_ms=timestamp_ms,
            s3_key=s3_key,
            box_x=box_x,
            box_y=box_y,
            box_w=box_w,
            box_h=box_h,
        )
        orm = KeyframeORM(
            id=domain_entity.id,
            master_media_id=master_media_id,
            media_segment_id=media_segment_id,
            timestamp_ms=timestamp_ms,
            s3_key=s3_key,
            box_x=box_x,
            box_y=box_y,
            box_w=box_w,
            box_h=box_h,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_keyframe(orm)

    async def get_keyframe(self, keyframe_id: uuid.UUID) -> Keyframe | None:
        """Fetch keyframe by ID."""
        stmt = select(KeyframeORM).where(KeyframeORM.id == keyframe_id)
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_keyframe(orm) if orm else None

    async def list_keyframes_by_media(self, master_media_id: uuid.UUID) -> list[Keyframe]:
        """List all keyframes belonging to a master media recording."""
        stmt = (
            select(KeyframeORM)
            .where(KeyframeORM.master_media_id == master_media_id)
            .order_by(KeyframeORM.timestamp_ms.asc().nulls_first())
        )
        result = await self._session.execute(stmt)
        return [_to_domain_keyframe(row) for row in result.scalars().all()]

    async def delete_keyframes_by_media(self, master_media_id: uuid.UUID) -> None:
        """Delete all keyframes for a master media recording (used during partial retry cleanup)."""
        stmt = delete(KeyframeORM).where(KeyframeORM.master_media_id == master_media_id)
        await self._session.execute(stmt)
        await self._session.flush()

    async def delete_segments_by_media(self, master_media_id: uuid.UUID) -> None:
        """Delete all segments for a master media recording (used during partial retry cleanup)."""
        stmt = delete(MediaSegmentORM).where(MediaSegmentORM.master_media_id == master_media_id)
        await self._session.execute(stmt)
        await self._session.flush()

    async def create_evidence_anchor(
        self,
        claim_id: uuid.UUID,
        master_media_id: uuid.UUID,
        media_segment_id: uuid.UUID | None = None,
        transcript_id: uuid.UUID | None = None,
        keyframe_id: uuid.UUID | None = None,
        confidence_score: float | None = None,
        anchor_id: uuid.UUID | None = None,
    ) -> ClaimEvidenceAnchor:
        """Persist a composite evidence anchor grounding a claim in primary media."""
        domain_entity = ClaimEvidenceAnchor(
            id=anchor_id or generate_uuid7(),
            claim_id=claim_id,
            master_media_id=master_media_id,
            media_segment_id=media_segment_id,
            transcript_id=transcript_id,
            keyframe_id=keyframe_id,
            confidence_score=confidence_score,
        )
        orm = ClaimEvidenceAnchorORM(
            id=domain_entity.id,
            claim_id=claim_id,
            master_media_id=master_media_id,
            media_segment_id=media_segment_id,
            transcript_id=transcript_id,
            keyframe_id=keyframe_id,
            confidence_score=confidence_score,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_anchor(orm)

    async def list_anchors_for_claim(self, claim_id: uuid.UUID) -> list[ClaimEvidenceAnchor]:
        """Retrieve all primary evidence anchors grounding a claim."""
        stmt = (
            select(ClaimEvidenceAnchorORM)
            .where(ClaimEvidenceAnchorORM.claim_id == claim_id)
            .order_by(ClaimEvidenceAnchorORM.created_at.asc())
        )
        result = await self._session.execute(stmt)
        return [_to_domain_anchor(row) for row in result.scalars().all()]

    async def list_anchors_by_media(self, master_media_id: uuid.UUID) -> list[ClaimEvidenceAnchor]:
        """Retrieve all primary evidence anchors grounded in a master media asset."""
        stmt = (
            select(ClaimEvidenceAnchorORM)
            .where(ClaimEvidenceAnchorORM.master_media_id == master_media_id)
            .order_by(ClaimEvidenceAnchorORM.created_at.asc())
        )
        result = await self._session.execute(stmt)
        return [_to_domain_anchor(row) for row in result.scalars().all()]

    async def delete_anchors_by_media(self, master_media_id: uuid.UUID) -> None:
        """Delete all evidence anchors grounded in a master media asset (used during partial retry cleanup)."""
        stmt = delete(ClaimEvidenceAnchorORM).where(
            ClaimEvidenceAnchorORM.master_media_id == master_media_id
        )
        await self._session.execute(stmt)
        await self._session.flush()

    async def delete_transcripts_by_media(
        self, master_media_id: uuid.UUID, only_unverified: bool = True
    ) -> None:
        """Delete transcripts for a master media asset (used during partial retry cleanup)."""
        if only_unverified:
            stmt = delete(TranscriptORM).where(
                TranscriptORM.master_media_id == master_media_id,
                TranscriptORM.is_verified == False,  # noqa: E712
            )
        else:
            stmt = delete(TranscriptORM).where(
                TranscriptORM.master_media_id == master_media_id
            )
        await self._session.execute(stmt)
        await self._session.flush()
