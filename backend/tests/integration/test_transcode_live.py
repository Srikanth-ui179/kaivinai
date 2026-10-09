"""Live integration tests for Stage 15 media transcoding worker with real FFmpeg and local stack.

Requires:
- Running PostgreSQL database (with 22 Phase 3 schema tables).
- Running MinIO S3 object storage (with 'kaivinai-media' bucket).
- FFmpeg and ffprobe executables available on system.
"""

from __future__ import annotations

import asyncio
import hashlib
import subprocess
import tempfile
import uuid
from collections.abc import Generator
from pathlib import Path
from typing import Any
from unittest.mock import patch

import httpx
import pytest

from app.adapters.storage.base import ObjectNotFoundError
from app.adapters.storage.s3 import S3StorageAdapter, build_derivative_key, build_vault_key
from app.core.config import get_settings
from app.core.redis import check_redis_health, get_redis_client
from app.db.base import generate_uuid7
from app.db.models.craft import ArtisanProfile, CraftTradition
from app.db.models.identity import User
from app.db.session import (
    check_database_health,
    dispose_engine,
    get_async_session,
    get_session_factory,
)
from app.domain.consent import AccessScope, UsageRights
from app.domain.evidence import MediaType
from app.domain.identity import UserRole
from app.repositories.consent_repo import ConsentRepository
from app.repositories.evidence_repo import EvidenceRepository
from app.workers.transcode_tasks import (
    ConcurrentExecutionError,
    ConsentRevokedError,
    DistributedMediaLock,
    execute_media_transcoding,
    get_ffmpeg_bin,
    transcode_media,
)


@pytest.fixture(autouse=True)
def cleanup_database_engine() -> Generator[None, None, None]:
    """Ensure clean async engine disposal across test event loops."""
    yield
    asyncio.run(dispose_engine())


def _ffmpeg_is_available() -> bool:
    try:
        bin_path = get_ffmpeg_bin()
        res = subprocess.run([bin_path, "-version"], capture_output=True, timeout=5.0)
        return res.returncode == 0
    except Exception:
        return False


async def _check_minio_health(endpoint_url: str) -> bool:
    try:
        async with httpx.AsyncClient(timeout=1.5) as client:
            resp = await client.get(endpoint_url)
            return resp.status_code in (200, 403, 404)
    except Exception:
        return False


async def _check_live_transcode_stack_available() -> bool:
    if not _ffmpeg_is_available():
        return False
    settings = get_settings()
    if not await check_database_health():
        return False
    if not await check_redis_health():
        return False
    if not await _check_minio_health(settings.S3_ENDPOINT_URL):
        return False
    return True


def create_synthetic_test_video(
    output_path: Path, duration_s: float = 1.5, with_audio: bool = True
) -> None:
    """Generate a tiny valid MP4 video fixture using FFmpeg synthetic sources."""
    ffmpeg_bin = get_ffmpeg_bin()
    cmd = [
        ffmpeg_bin,
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"testsrc=duration={duration_s}:size=320x240:rate=10",
    ]
    if with_audio:
        cmd.extend(
            [
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency=1000:duration={duration_s}",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "64k",
                "-t",
                str(duration_s),
            ]
        )
    else:
        cmd.extend(
            [
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-an",
                "-t",
                str(duration_s),
            ]
        )
    cmd.append(str(output_path))
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15.0, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Failed to generate synthetic video fixture: {proc.stderr}")


@pytest.mark.asyncio
async def test_live_video_transcoding_pipeline() -> None:
    """End-to-end integration test of video normalization, audio splitting, and keyframes."""
    if not await _check_live_transcode_stack_available():
        pytest.skip(
            "Live dependencies (FFmpeg, PostgreSQL, Redis, or MinIO) not available in environment."
        )

    storage = S3StorageAdapter.from_settings()

    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
        fixture_path = Path(tmp.name)

    try:
        create_synthetic_test_video(fixture_path, duration_s=2.0, with_audio=True)
        video_bytes = fixture_path.read_bytes()
        sha256_hash = hashlib.sha256(video_bytes).hexdigest()

        async for session in get_async_session():
            evidence_repo = EvidenceRepository(session)
            consent_repo = ConsentRepository(session)

            # 1. Setup User, Artisan, Tradition, and ConsentDeed
            user = User(
                id=generate_uuid7(),
                email=f"artisan_{uuid.uuid4().hex[:6]}@thanjavur.in",
                username=f"artisan_{uuid.uuid4().hex[:6]}",
                hashed_password="secure_password_hash",
                role=UserRole.ARTISAN.value,
                is_active=True,
            )
            session.add(user)
            await session.flush()

            tradition = CraftTradition(
                id=generate_uuid7(),
                name=f"Thanjavur Bronze Casting {uuid.uuid4().hex[:6]}",
                code=f"TBC_{uuid.uuid4().hex[:6]}",
                origin_region="Tamil Nadu",
                description="Ancient lost-wax bronze casting",
            )
            session.add(tradition)
            await session.flush()

            artisan = ArtisanProfile(
                id=generate_uuid7(),
                user_id=user.id,
                tradition_id=tradition.id,
                full_name="Master Sthapati",
                workshop_name="Swamimalai Traditional Workshop",
            )
            session.add(artisan)
            await session.flush()

            _ = await consent_repo.create_deed(
                artisan_id=artisan.id,
                access_scope=AccessScope.PUBLIC,
                usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
                allows_ai_processing=True,
                allows_evaluation_use=True,
            )

            # 2. Place original video in master-vault
            vault_key = build_vault_key(artisan.id, sha256_hash, ext="mp4")
            # Directly place in vault using atomic method or staging promote
            staging_key = f"staging/{artisan.id}/{uuid.uuid4().hex[:8]}_test.mp4"
            await storage.put_object(staging_key, video_bytes, content_type="video/mp4")
            await storage.promote_staging_to_vault(
                staging_key, vault_key, expected_sha256=sha256_hash
            )

            # 3. Create MasterMediaAsset record
            master_asset = await evidence_repo.create_master_media(
                artisan_id=artisan.id,
                tradition_id=tradition.id,
                sha256_checksum=sha256_hash,
                s3_key=vault_key,
                filename="swamimalai_bronze.mp4",
                mime_type="video/mp4",
                file_size_bytes=len(video_bytes),
                media_type=MediaType.VIDEO,
            )
            await session.commit()

            # 4. Execute transcoding pipeline
            result = await execute_media_transcoding(
                media_asset_id=master_asset.id,
                options={
                    "segment_duration_seconds": 1.0,
                    "keyframe_interval_seconds": 0.5,
                    "max_keyframes": 5,
                },
                session=session,
                storage_adapter=storage,
            )
            await session.commit()

            assert result["status"] == "COMPLETED"
            assert result["media_asset_id"] == str(master_asset.id)
            assert result["duration_ms"] is not None and result["duration_ms"] > 0
            assert result["segment_count"] >= 1
            assert result["keyframe_count"] >= 1
            assert result["normalized_video_key"] is not None
            assert result["normalized_audio_key"] is not None

            # 5. Verify derivatives in storage
            norm_video_obj = await storage.get_object(result["normalized_video_key"])
            assert norm_video_obj.metadata.content_length > 0
            assert norm_video_obj.metadata.content_type == "video/mp4"

            norm_audio_obj = await storage.get_object(result["normalized_audio_key"])
            assert norm_audio_obj.metadata.content_length > 0
            assert norm_audio_obj.metadata.content_type == "audio/wav"

            # 6. Verify master vault immutability (original bytes unchanged)
            vault_obj = await storage.get_object(vault_key)
            assert len(vault_obj.content) == len(video_bytes)
            assert hashlib.sha256(vault_obj.content).hexdigest() == sha256_hash

            # 7. Verify persisted relational records
            segments = await evidence_repo.list_segments_by_media(master_asset.id)
            assert len(segments) == result["segment_count"]
            for seg in segments:
                assert seg.start_ms >= 0
                assert seg.end_ms >= seg.start_ms

            keyframes = await evidence_repo.list_keyframes_by_media(master_asset.id)
            assert len(keyframes) == result["keyframe_count"]
            for kf in keyframes:
                assert kf.timestamp_ms is not None
                assert kf.s3_key.startswith("derivatives/")
                # Verify keyframe image exists in MinIO
                kf_obj = await storage.get_object(kf.s3_key)
                assert kf_obj.metadata.content_length > 0
                assert kf_obj.metadata.content_type == "image/jpeg"

            # 8. Test Celery task wrapper and idempotency
            celery_res = transcode_media.apply(
                kwargs={"payload": {"media_asset_id": str(master_asset.id)}}
            ).get()
            assert celery_res["status"] == "ALREADY_PROCESSED"
            assert celery_res["is_idempotent_skip"] is True

            # Cleanup storage derivatives
            await storage.delete_object(result["normalized_video_key"])
            await storage.delete_object(result["normalized_audio_key"])
            for kf in keyframes:
                await storage.delete_object(kf.s3_key)

    finally:
        fixture_path.unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_live_silent_video_transcoding() -> None:
    """Verify transcoding handles video without audio gracefully."""
    if not await _check_live_transcode_stack_available():
        pytest.skip(
            "Live dependencies (FFmpeg, PostgreSQL, Redis, or MinIO) not available in environment."
        )

    storage = S3StorageAdapter.from_settings()

    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
        fixture_path = Path(tmp.name)

    try:
        create_synthetic_test_video(fixture_path, duration_s=1.0, with_audio=False)
        video_bytes = fixture_path.read_bytes()
        sha256_hash = hashlib.sha256(video_bytes).hexdigest()

        async for session in get_async_session():
            evidence_repo = EvidenceRepository(session)
            consent_repo = ConsentRepository(session)

            user = User(
                id=generate_uuid7(),
                email=f"silent_{uuid.uuid4().hex[:6]}@thanjavur.in",
                username=f"silent_{uuid.uuid4().hex[:6]}",
                hashed_password="secure_password_hash",
                role=UserRole.ARTISAN.value,
                is_active=True,
            )
            session.add(user)
            await session.flush()

            tradition = CraftTradition(
                id=generate_uuid7(),
                name=f"Thanjavur Silent Bronze {uuid.uuid4().hex[:6]}",
                code=f"TSB_{uuid.uuid4().hex[:6]}",
                origin_region="Tamil Nadu",
                description="Testing silent video",
            )
            session.add(tradition)
            await session.flush()

            artisan = ArtisanProfile(
                id=generate_uuid7(),
                user_id=user.id,
                tradition_id=tradition.id,
                full_name="Master Artisan Silent",
                workshop_name="Silent Craft Studio",
            )
            session.add(artisan)
            await session.flush()

            await consent_repo.create_deed(
                artisan_id=artisan.id,
                access_scope=AccessScope.PUBLIC,
                usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
                allows_ai_processing=True,
            )

            vault_key = build_vault_key(artisan.id, sha256_hash, ext="mp4")
            staging_key = f"staging/{artisan.id}/{uuid.uuid4().hex[:8]}_silent.mp4"
            await storage.put_object(staging_key, video_bytes, content_type="video/mp4")
            await storage.promote_staging_to_vault(
                staging_key, vault_key, expected_sha256=sha256_hash
            )

            master_asset = await evidence_repo.create_master_media(
                artisan_id=artisan.id,
                tradition_id=tradition.id,
                sha256_checksum=sha256_hash,
                s3_key=vault_key,
                filename="silent_video.mp4",
                mime_type="video/mp4",
                file_size_bytes=len(video_bytes),
                media_type=MediaType.VIDEO,
            )
            await session.commit()

            result = await execute_media_transcoding(
                media_asset_id=master_asset.id,
                session=session,
                storage_adapter=storage,
            )
            await session.commit()

            assert result["status"] == "COMPLETED"
            assert result["normalized_video_key"] is not None
            assert result["normalized_audio_key"] is None  # No audio in source
            assert result["segment_count"] >= 1  # Visual segments created
            assert result["keyframe_count"] >= 1  # Keyframes created

            # Cleanup derivatives
            await storage.delete_object(result["normalized_video_key"])
    finally:
        fixture_path.unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_live_partial_failure_and_retry_recovery() -> None:
    """Verify that a partially completed transcoding run recovers on retry instead of false-skipping."""
    if not await _check_live_transcode_stack_available():
        pytest.skip(
            "Live dependencies (FFmpeg, PostgreSQL, Redis, or MinIO) not available in environment."
        )

    storage = S3StorageAdapter.from_settings()

    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
        fixture_path = Path(tmp.name)

    try:
        create_synthetic_test_video(fixture_path, duration_s=1.0, with_audio=True)
        video_bytes = fixture_path.read_bytes()
        sha256_hash = hashlib.sha256(video_bytes).hexdigest()

        async for session in get_async_session():
            evidence_repo = EvidenceRepository(session)
            consent_repo = ConsentRepository(session)

            user = User(
                id=generate_uuid7(),
                email=f"partial_{uuid.uuid4().hex[:6]}@thanjavur.in",
                username=f"partial_{uuid.uuid4().hex[:6]}",
                hashed_password="secure_password_hash",
                role=UserRole.ARTISAN.value,
                is_active=True,
            )
            session.add(user)
            await session.flush()

            tradition = CraftTradition(
                id=generate_uuid7(),
                name=f"Thanjavur Partial Bronze {uuid.uuid4().hex[:6]}",
                code=f"TPB_{uuid.uuid4().hex[:6]}",
                origin_region="Tamil Nadu",
                description="Testing partial recovery",
            )
            session.add(tradition)
            await session.flush()

            artisan = ArtisanProfile(
                id=generate_uuid7(),
                user_id=user.id,
                tradition_id=tradition.id,
                full_name="Master Artisan Partial",
                workshop_name="Partial Craft Studio",
            )
            session.add(artisan)
            await session.flush()

            await consent_repo.create_deed(
                artisan_id=artisan.id,
                access_scope=AccessScope.PUBLIC,
                usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
                allows_ai_processing=True,
                allows_evaluation_use=True,
            )

            vault_key = build_vault_key(artisan.id, sha256_hash, ext="mp4")
            staging_key = f"staging/{artisan.id}/{uuid.uuid4().hex[:8]}_partial.mp4"
            await storage.put_object(staging_key, video_bytes, content_type="video/mp4")
            await storage.promote_staging_to_vault(
                staging_key, vault_key, expected_sha256=sha256_hash
            )

            master_asset = await evidence_repo.create_master_media(
                artisan_id=artisan.id,
                tradition_id=tradition.id,
                sha256_checksum=sha256_hash,
                s3_key=vault_key,
                filename="partial_test.mp4",
                mime_type="video/mp4",
                file_size_bytes=len(video_bytes),
                media_type=MediaType.VIDEO,
            )
            await session.commit()

            # SIMULATE PARTIAL FAILURE: inject a stray/partial segment in DB without completion manifest
            stray_seg = await evidence_repo.create_segment(
                master_media_id=master_asset.id,
                start_ms=0,
                end_ms=500,
                segment_label="Stray Partial Segment",
            )
            await session.commit()

            # Confirm stray segment exists and manifest is missing
            stray_segments = await evidence_repo.list_segments_by_media(master_asset.id)
            assert len(stray_segments) == 1
            assert stray_segments[0].id == stray_seg.id

            # Execute transcoding: must detect incomplete pipeline, delete stray segment, and finish cleanly
            retry_res = await execute_media_transcoding(
                media_asset_id=master_asset.id,
                session=session,
                storage_adapter=storage,
            )
            await session.commit()

            assert retry_res["status"] == "COMPLETED"
            assert retry_res["segment_count"] >= 1
            assert retry_res["keyframe_count"] >= 1

            # Verify stray segment was replaced by clean pipeline segments
            current_segments = await evidence_repo.list_segments_by_media(master_asset.id)
            assert stray_seg.id not in [s.id for s in current_segments]
            assert len(current_segments) == retry_res["segment_count"]

            # Subsequent execution must now safely skip idempotently
            idempotent_res = await execute_media_transcoding(
                media_asset_id=master_asset.id,
                session=session,
                storage_adapter=storage,
            )
            assert idempotent_res["status"] == "ALREADY_PROCESSED"
            assert idempotent_res["is_idempotent_skip"] is True

            # Cleanup derivatives
            await storage.delete_object(retry_res["normalized_video_key"])
            if retry_res.get("normalized_audio_key"):
                await storage.delete_object(retry_res["normalized_audio_key"])
    finally:
        fixture_path.unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_live_consent_revocation_at_checkpoints() -> None:
    """Verify that revoking consent causes transcoding to fail closed."""
    if not await _check_live_transcode_stack_available():
        pytest.skip(
            "Live dependencies (FFmpeg, PostgreSQL, Redis, or MinIO) not available in environment."
        )

    storage = S3StorageAdapter.from_settings()

    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
        fixture_path = Path(tmp.name)

    try:
        create_synthetic_test_video(fixture_path, duration_s=1.0, with_audio=False)
        video_bytes = fixture_path.read_bytes()
        sha256_hash = hashlib.sha256(video_bytes).hexdigest()

        async for session in get_async_session():
            evidence_repo = EvidenceRepository(session)
            consent_repo = ConsentRepository(session)

            user = User(
                id=generate_uuid7(),
                email=f"revoke_{uuid.uuid4().hex[:6]}@thanjavur.in",
                username=f"revoke_{uuid.uuid4().hex[:6]}",
                hashed_password="secure_password_hash",
                role=UserRole.ARTISAN.value,
                is_active=True,
            )
            session.add(user)
            await session.flush()

            tradition = CraftTradition(
                id=generate_uuid7(),
                name=f"Thanjavur Revoke Bronze {uuid.uuid4().hex[:6]}",
                code=f"TRB_{uuid.uuid4().hex[:6]}",
                origin_region="Tamil Nadu",
                description="Testing consent revocation",
            )
            session.add(tradition)
            await session.flush()

            artisan = ArtisanProfile(
                id=generate_uuid7(),
                user_id=user.id,
                tradition_id=tradition.id,
                full_name="Master Artisan Revoke",
                workshop_name="Revoke Craft Studio",
            )
            session.add(artisan)
            await session.flush()

            # Create deed that explicitly forbids AI processing
            await consent_repo.create_deed(
                artisan_id=artisan.id,
                access_scope=AccessScope.RESTRICTED_COMMUNITY,
                usage_rights=UsageRights.ALL_RIGHTS_RESERVED,
                allows_ai_processing=False,
                allows_evaluation_use=False,
            )

            vault_key = build_vault_key(artisan.id, sha256_hash, ext="mp4")
            staging_key = f"staging/{artisan.id}/{uuid.uuid4().hex[:8]}_revoke.mp4"
            await storage.put_object(staging_key, video_bytes, content_type="video/mp4")
            await storage.promote_staging_to_vault(
                staging_key, vault_key, expected_sha256=sha256_hash
            )

            master_asset = await evidence_repo.create_master_media(
                artisan_id=artisan.id,
                tradition_id=tradition.id,
                sha256_checksum=sha256_hash,
                s3_key=vault_key,
                filename="revoke_test.mp4",
                mime_type="video/mp4",
                file_size_bytes=len(video_bytes),
                media_type=MediaType.VIDEO,
            )
            await session.commit()

            # Execute transcoding: must fail closed because allows_ai_processing=False
            with pytest.raises(ConsentRevokedError, match="forbids AI processing"):
                await execute_media_transcoding(
                    media_asset_id=master_asset.id,
                    session=session,
                    storage_adapter=storage,
                )
    finally:
        fixture_path.unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_live_concurrent_task_locking() -> None:
    """Verify live Redis distributed lock prevents concurrent processing of the same asset."""
    if not await check_redis_health():
        pytest.skip("Local Redis backing service is offline; skipping live lock contention test.")

    storage = S3StorageAdapter.from_settings()
    asset_id = generate_uuid7()

    redis = get_redis_client()
    lock_key = f"kaivinai:lock:transcode:{asset_id}"
    await redis.set(lock_key, "active_worker_token", ex=60)

    try:
        # Attempting execution while lock is held must raise ConcurrentExecutionError immediately
        with pytest.raises(ConcurrentExecutionError, match="currently being processed"):
            await execute_media_transcoding(
                media_asset_id=asset_id,
                storage_adapter=storage,
            )
    finally:
        await redis.delete(lock_key)
        await redis.aclose()


@pytest.mark.asyncio
async def test_live_consent_revocation_between_checkpoints() -> None:
    """Verify live fail-closed behavior when artisan consent is revoked mid-flight between checkpoints."""
    if not await _check_live_transcode_stack_available():
        pytest.skip(
            "Live dependencies (FFmpeg, PostgreSQL, Redis, or MinIO) not available in environment."
        )

    storage = S3StorageAdapter.from_settings()

    temp_dir = tempfile.gettempdir()
    fixture_path = Path(temp_dir) / f"fixture_live_revoke_{uuid.uuid4().hex[:8]}.mp4"
    create_synthetic_test_video(fixture_path, duration_s=1.0, with_audio=True)

    try:
        video_bytes = fixture_path.read_bytes()
        sha256_hash = hashlib.sha256(video_bytes).hexdigest()

        async for session in get_async_session():
            consent_repo = ConsentRepository(session)
            evidence_repo = EvidenceRepository(session)

            user = User(
                id=generate_uuid7(),
                email=f"midrevoke_{uuid.uuid4().hex[:6]}@example.com",
                username=f"midrevoke_{uuid.uuid4().hex[:6]}",
                hashed_password="secure_password_hash",
                role=UserRole.ARTISAN.value,
                is_active=True,
            )
            session.add(user)
            await session.flush()

            tradition = CraftTradition(
                id=generate_uuid7(),
                name=f"Thanjavur MidRevoke {uuid.uuid4().hex[:6]}",
                code=f"TMR_{uuid.uuid4().hex[:6]}",
                origin_region="Tamil Nadu",
                description="Testing mid-flight consent revocation",
            )
            session.add(tradition)
            await session.flush()

            artisan = ArtisanProfile(
                id=generate_uuid7(),
                user_id=user.id,
                tradition_id=tradition.id,
                full_name="Master Artisan MidRevoke",
                workshop_name="MidRevoke Studio",
            )
            session.add(artisan)
            await session.flush()

            # Create initially valid and active consent deed
            deed = await consent_repo.create_deed(
                artisan_id=artisan.id,
                access_scope=AccessScope.PUBLIC,
                usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
                allows_ai_processing=True,
                allows_evaluation_use=True,
            )

            vault_key = build_vault_key(artisan.id, sha256_hash, ext="mp4")
            staging_key = f"staging/{artisan.id}/{uuid.uuid4().hex[:8]}_midrevoke.mp4"
            await storage.put_object(staging_key, video_bytes, content_type="video/mp4")
            await storage.promote_staging_to_vault(
                staging_key, vault_key, expected_sha256=sha256_hash
            )

            master_asset = await evidence_repo.create_master_media(
                artisan_id=artisan.id,
                tradition_id=tradition.id,
                sha256_checksum=sha256_hash,
                s3_key=vault_key,
                filename="midrevoke_test.mp4",
                mime_type="video/mp4",
                file_size_bytes=len(video_bytes),
                media_type=MediaType.VIDEO,
            )
            await session.commit()

            # Dynamically revoke consent right at Checkpoint 3 (pre_persistence)
            from app.workers import transcode_tasks

            target_deed_id = deed.id
            check_fn = transcode_tasks._check_consent_at_checkpoint

            async def revoke_on_pre_persistence(
                c_repo: ConsentRepository,
                art_id: uuid.UUID,
                checkpoint: str,
                deed_id: uuid.UUID = target_deed_id,
                base_check: Any = check_fn,
            ) -> None:
                if checkpoint == "pre_persistence":
                    # Revoke in an independent session to simulate out-of-band revocation
                    session_factory = get_session_factory()
                    async with session_factory() as rev_sess:
                        r_repo = ConsentRepository(rev_sess)
                        await r_repo.revoke_deed(deed_id)
                        await rev_sess.commit()
                await base_check(c_repo, art_id, checkpoint)

            with patch(
                "app.workers.transcode_tasks._check_consent_at_checkpoint",
                side_effect=revoke_on_pre_persistence,
            ):
                with pytest.raises(ConsentRevokedError, match="checkpoint 'pre_persistence'"):
                    await execute_media_transcoding(
                        media_asset_id=master_asset.id,
                        storage_adapter=storage,
                    )

            # Assert fail-closed invariants:
            # 1. No keyframe records exist in DB
            keyframes = await evidence_repo.list_keyframes_by_media(master_asset.id)
            assert len(keyframes) == 0

            # 2. No completion manifest exists in object storage
            manifest_key = build_derivative_key(master_asset.id, "transcode_manifest.json")
            with pytest.raises(ObjectNotFoundError):
                await storage.get_object(manifest_key)
    finally:
        fixture_path.unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_live_distributed_lock_renewal_beyond_original_ttl() -> None:
    """Verify live Redis lock is renewed by watchdog past original TTL and remains held."""
    if not await check_redis_health():
        pytest.skip("Local Redis backing service is offline; skipping live lock renewal test.")

    redis = get_redis_client()
    lock_key = f"kaivinai:lock:live_renewal:{uuid.uuid4().hex[:8]}"
    token = str(uuid.uuid4())

    lock = DistributedMediaLock(
        redis=redis,
        lock_key=lock_key,
        token=token,
        ttl_seconds=2,  # 2 seconds TTL
        heartbeat_seconds=0.3,  # renews every 300ms
    )

    try:
        acquired = await lock.acquire()
        assert acquired is True

        # Wait 3.0 seconds (well beyond original 2s TTL)
        await asyncio.sleep(3.0)

        # Verify key is still held in Redis with our token
        current_val = await redis.get(lock_key)
        assert current_val == token

        # Assert lock is still held
        await lock.assert_held()
    finally:
        await lock.release()
        released_val = await redis.get(lock_key)
        assert released_val is None
        await redis.aclose()


@pytest.mark.asyncio
async def test_live_distributed_lock_ownership_loss_aborts_pipeline() -> None:
    """Verify that stealing the lock mid-flight causes immediate pipeline abort without DB commit or manifest."""
    if not await _check_live_transcode_stack_available():
        pytest.skip(
            "Live dependencies (FFmpeg, PostgreSQL, Redis, or MinIO) not available in environment."
        )

    storage = S3StorageAdapter.from_settings()
    temp_dir = tempfile.gettempdir()
    fixture_path = Path(temp_dir) / f"fixture_live_lockloss_{uuid.uuid4().hex[:8]}.mp4"
    create_synthetic_test_video(fixture_path, duration_s=1.0, with_audio=True)

    try:
        video_bytes = fixture_path.read_bytes()
        sha256_hash = hashlib.sha256(video_bytes).hexdigest()

        async for session in get_async_session():
            consent_repo = ConsentRepository(session)
            evidence_repo = EvidenceRepository(session)

            user = User(
                id=generate_uuid7(),
                email=f"lockloss_{uuid.uuid4().hex[:6]}@example.com",
                username=f"lockloss_{uuid.uuid4().hex[:6]}",
                hashed_password="secure_password_hash",
                role=UserRole.ARTISAN.value,
                is_active=True,
            )
            session.add(user)
            await session.flush()

            tradition = CraftTradition(
                id=generate_uuid7(),
                name=f"Thanjavur LockLoss {uuid.uuid4().hex[:6]}",
                code=f"TLL_{uuid.uuid4().hex[:6]}",
                origin_region="Tamil Nadu",
                description="Testing lock loss abortion",
            )
            session.add(tradition)
            await session.flush()

            artisan = ArtisanProfile(
                id=generate_uuid7(),
                user_id=user.id,
                tradition_id=tradition.id,
                full_name="Master Artisan LockLoss",
                workshop_name="LockLoss Studio",
            )
            session.add(artisan)
            await session.flush()

            await consent_repo.create_deed(
                artisan_id=artisan.id,
                access_scope=AccessScope.PUBLIC,
                usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
                allows_ai_processing=True,
                allows_evaluation_use=True,
            )

            vault_key = build_vault_key(artisan.id, sha256_hash, ext="mp4")
            staging_key = f"staging/{artisan.id}/{uuid.uuid4().hex[:8]}_lockloss.mp4"
            await storage.put_object(staging_key, video_bytes, content_type="video/mp4")
            await storage.promote_staging_to_vault(
                staging_key, vault_key, expected_sha256=sha256_hash
            )

            master_asset = await evidence_repo.create_master_media(
                artisan_id=artisan.id,
                tradition_id=tradition.id,
                sha256_checksum=sha256_hash,
                s3_key=vault_key,
                filename="lockloss_test.mp4",
                mime_type="video/mp4",
                file_size_bytes=len(video_bytes),
                media_type=MediaType.VIDEO,
            )
            await session.commit()

            # Hook into Checkpoint 2 to overwrite the lock in Redis, simulating another worker seizing it
            from app.workers import transcode_tasks

            orig_check = transcode_tasks._check_consent_at_checkpoint
            asset_lock_key = f"kaivinai:lock:transcode:{master_asset.id}"

            async def steal_lock_at_post_transcode(
                c_repo: ConsentRepository,
                art_id: uuid.UUID,
                checkpoint: str,
                l_key: str = asset_lock_key,
                base_check: Any = orig_check,
            ) -> None:
                if checkpoint == "post_transcode":
                    r_client = get_redis_client()
                    # Overwrite key with rogue worker token
                    await r_client.set(l_key, "rogue-worker-seized-lock", ex=60)
                    await r_client.aclose()
                await base_check(c_repo, art_id, checkpoint)

            with patch(
                "app.workers.transcode_tasks._check_consent_at_checkpoint",
                side_effect=steal_lock_at_post_transcode,
            ):
                with pytest.raises(ConcurrentExecutionError, match="ownership"):
                    await execute_media_transcoding(
                        media_asset_id=master_asset.id,
                        storage_adapter=storage,
                    )

            # Assert fail-closed: no keyframes committed in DB
            keyframes = await evidence_repo.list_keyframes_by_media(master_asset.id)
            assert len(keyframes) == 0

            # Assert no completion manifest written to storage
            manifest_key = build_derivative_key(master_asset.id, "transcode_manifest.json")
            with pytest.raises(ObjectNotFoundError):
                await storage.get_object(manifest_key)

            # Clean up the rogue lock
            clean_redis = get_redis_client()
            await clean_redis.delete(asset_lock_key)
            await clean_redis.aclose()
    finally:
        fixture_path.unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_live_distributed_lock_safe_release_never_deletes_other_worker_lock() -> None:
    """Verify that releasing a lock when ownership was seized never deletes the new owner's key."""
    if not await check_redis_health():
        pytest.skip("Local Redis backing service is offline; skipping live lock safe release test.")

    redis = get_redis_client()
    lock_key = f"kaivinai:lock:live_safe_release:{uuid.uuid4().hex[:8]}"
    token_a = "worker-a-token"
    token_b = "worker-b-token"

    lock_a = DistributedMediaLock(
        redis=redis,
        lock_key=lock_key,
        token=token_a,
        ttl_seconds=30,
        heartbeat_seconds=10.0,
    )

    try:
        await lock_a.acquire()
        assert await redis.get(lock_key) == token_a

        # Worker B seizes the lock (overwrites key with token_b)
        await redis.set(lock_key, token_b, ex=60)

        # Worker A attempts to release
        await lock_a.release()

        # Key must STILL exist in Redis and must STILL equal token_b!
        assert await redis.get(lock_key) == token_b
    finally:
        await redis.delete(lock_key)
        await redis.aclose()
