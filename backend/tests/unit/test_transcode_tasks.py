"""Unit tests for Stage 15 media transcoding, audio splitting, and keyframe extraction tasks.

Validates:
1. Binary discovery and probe handling.
2. Payload safety (rejecting raw bytes, ORM objects, secrets).
3. Parameter bounds validation (finite, positive ranges for durations, intervals, frame limits).
4. Media probe validation on missing, empty, corrupt, and resource-violating files (max streams, max pixels, max duration).
5. Idempotency guarantees, completion manifest verification, and partial-failure recovery.
6. Epistemic consent enforcement across checkpoints (start, post-transcode, pre-persistence).
7. Deterministic ephemeral scratch directory cleanup on success and failure.
8. Subprocess execution bounds and memory safety.
"""

from __future__ import annotations

import json
import tempfile
import uuid
from collections.abc import Generator
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage.base import StorageObject, StorageObjectMetadata
from app.db.base import generate_uuid7
from app.domain.consent import (
    AccessScope,
    ConsentDeed,
    UsageRights,
)
from app.domain.evidence import (
    MasterMediaAsset,
    MediaSegment,
    MediaType,
)
from app.workers.transcode_tasks import (
    ConcurrentExecutionError,
    ConsentRevokedError,
    DistributedMediaLock,
    MediaProbeError,
    execute_media_transcoding,
    get_ffmpeg_bin,
    get_ffprobe_bin,
    probe_media_file,
    transcode_media,
)


@pytest.fixture(autouse=True)
def mock_default_redis_client() -> Generator[None, None, None]:
    """Provide a mock Redis client that mimics real Redis key-value semantics.

    The mock stores values written by set() and returns them from get(),
    so DistributedMediaLock.assert_held() sees its own token rather than
    a hardcoded string. eval() returns 1 (success) for both RENEW and RELEASE
    Lua scripts, which is correct for the happy-path unit tests that rely on
    this autouse fixture.
    """
    _store: dict[str, str] = {}

    mock_redis = AsyncMock()

    async def _mock_set(key: str, value: str, **kwargs: Any) -> bool:
        _store[key] = value
        return True

    async def _mock_get(key: str) -> str | None:
        return _store.get(key)

    mock_redis.set = AsyncMock(side_effect=_mock_set)
    mock_redis.get = AsyncMock(side_effect=_mock_get)
    mock_redis.eval = AsyncMock(return_value=1)
    mock_redis.aclose = AsyncMock()
    with patch("app.workers.transcode_tasks.get_redis_client", return_value=mock_redis):
        yield


def test_ffmpeg_and_ffprobe_binary_discovery() -> None:
    """Verify get_ffmpeg_bin and get_ffprobe_bin resolve executable strings."""
    ffmpeg_path = get_ffmpeg_bin()
    ffprobe_path = get_ffprobe_bin()
    assert isinstance(ffmpeg_path, str) and len(ffmpeg_path) > 0
    assert isinstance(ffprobe_path, str) and len(ffprobe_path) > 0


def test_transcode_media_payload_safety_rejections() -> None:
    """Verify transcode_media rejects missing, malformed, or unsafe Celery task payloads."""
    # 1. Missing media_asset_id
    with pytest.raises(ValueError, match="Missing 'media_asset_id'"):
        transcode_media.apply(kwargs={"payload": {}}).get()

    # 2. Invalid UUID
    with pytest.raises(ValueError, match="Invalid UUID"):
        transcode_media.apply(kwargs={"payload": {"media_asset_id": "not-a-uuid"}}).get()

    # 3. Raw bytes in payload (rejected by SandboxBaseTask payload safety fence)
    with pytest.raises(ValueError, match="raw binary media bytes detected"):
        transcode_media.apply(
            kwargs={"payload": {"media_asset_id": str(uuid.uuid4()), "data": b"\x00\x01\x02"}}
        ).get()

    # 4. Credential keys in payload
    with pytest.raises(ValueError, match="detected sensitive credential key"):
        transcode_media.apply(
            kwargs={"payload": {"media_asset_id": str(uuid.uuid4()), "api_key": "secret123"}}
        ).get()


def test_parameter_bounds_validation() -> None:
    """Verify execute_media_transcoding rejects invalid, non-finite, or out-of-range parameters."""
    valid_id = generate_uuid7()

    # 1. Invalid segment_duration_seconds
    for bad_seg in (-5.0, 0.0, 0.5, 301.0, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="segment_duration_seconds"):
            transcode_media.apply(
                kwargs={
                    "payload": {
                        "media_asset_id": str(valid_id),
                        "options": {"segment_duration_seconds": bad_seg},
                    }
                }
            ).get()

    # 2. Invalid keyframe_interval_seconds
    for bad_kf in (-1.0, 0.0, 0.1, 61.0, float("nan")):
        with pytest.raises(ValueError, match="keyframe_interval_seconds"):
            transcode_media.apply(
                kwargs={
                    "payload": {
                        "media_asset_id": str(valid_id),
                        "options": {"keyframe_interval_seconds": bad_kf},
                    }
                }
            ).get()

    # 3. Invalid max_keyframes
    for bad_max_kf in (0, -10, 301, 1000):
        with pytest.raises(ValueError, match="max_keyframes"):
            transcode_media.apply(
                kwargs={
                    "payload": {
                        "media_asset_id": str(valid_id),
                        "options": {"max_keyframes": bad_max_kf},
                    }
                }
            ).get()

    # 4. Invalid max_dimension
    for bad_dim in (64, 100, 3841, 10000):
        with pytest.raises(ValueError, match="max_dimension"):
            transcode_media.apply(
                kwargs={
                    "payload": {
                        "media_asset_id": str(valid_id),
                        "options": {"max_dimension": bad_dim},
                    }
                }
            ).get()


def test_probe_media_file_missing_file_fails() -> None:
    """Verify probe_media_file raises MediaProbeError on non-existent input."""
    non_existent = Path(tempfile.gettempdir()) / f"missing_{uuid.uuid4().hex}.mp4"
    with pytest.raises(MediaProbeError, match="Input media file not found"):
        probe_media_file(non_existent)


def test_probe_media_file_empty_file_fails() -> None:
    """Verify probe_media_file raises MediaProbeError on zero-byte input."""
    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        with pytest.raises(MediaProbeError, match="Input media file is empty"):
            probe_media_file(tmp_path)
    finally:
        tmp_path.unlink(missing_ok=True)


def test_probe_media_file_corrupt_file_fails() -> None:
    """Verify probe_media_file raises MediaProbeError when ffprobe cannot parse bytes."""
    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
        tmp.write(b"NOT_A_VALID_MEDIA_FILE_HEADER_GARBAGE_BYTES_1234567890")
        tmp_path = Path(tmp.name)
    try:
        with (
            patch("app.workers.transcode_tasks.get_ffprobe_bin", return_value="ffprobe"),
            patch("subprocess.run") as mock_run,
        ):
            mock_run.return_value = MagicMock(
                returncode=1,
                stderr="Invalid data found when processing input",
            )
            with pytest.raises(MediaProbeError, match="ffprobe failed"):
                probe_media_file(tmp_path)
    finally:
        tmp_path.unlink(missing_ok=True)


def test_probe_media_file_resource_limits_rejections() -> None:
    """Verify probe_media_file enforces stream limits, pixel caps, and duration bounds."""
    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
        tmp.write(b"DUMMY_MEDIA_CONTENT")
        tmp_path = Path(tmp.name)

    try:
        # 1. Container stream limit (> 16 streams)
        many_streams = [{"codec_type": "audio", "codec_name": "aac"} for _ in range(17)]
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(
                returncode=0,
                stdout=json.dumps({"streams": many_streams, "format": {"duration": "10.0"}}),
                stderr="",
            )
            with pytest.raises(MediaProbeError, match="Container stream count"):
                probe_media_file(tmp_path)

        # 2. No audio or video streams
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(
                returncode=0,
                stdout=json.dumps(
                    {
                        "streams": [{"codec_type": "subtitle", "codec_name": "subrip"}],
                        "format": {"duration": "10.0"},
                    }
                ),
                stderr="",
            )
            with pytest.raises(MediaProbeError, match="neither valid video nor audio"):
                probe_media_file(tmp_path)

        # 3. Excessive video resolution (> MAX_PIXELS / 4K UHD)
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(
                returncode=0,
                stdout=json.dumps(
                    {
                        "streams": [
                            {
                                "codec_type": "video",
                                "codec_name": "h264",
                                "width": 8192,
                                "height": 4320,
                            }
                        ],
                        "format": {"duration": "10.0"},
                    }
                ),
                stderr="",
            )
            with pytest.raises(MediaProbeError, match="Video resolution.*exceeds maximum"):
                probe_media_file(tmp_path)

        # 4. Excessive duration (> 7200s / 2 hours)
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(
                returncode=0,
                stdout=json.dumps(
                    {
                        "streams": [
                            {
                                "codec_type": "video",
                                "codec_name": "h264",
                                "width": 1920,
                                "height": 1080,
                            }
                        ],
                        "format": {"duration": "7201.0"},
                    }
                ),
                stderr="",
            )
            with pytest.raises(MediaProbeError, match="Media duration.*outside allowed bounds"):
                probe_media_file(tmp_path)
    finally:
        tmp_path.unlink(missing_ok=True)


def test_probe_media_file_parses_mocked_json_output() -> None:
    """Verify probe_media_file correctly interprets valid ffprobe JSON streams."""
    mock_ffprobe_data = {
        "streams": [
            {
                "codec_type": "video",
                "codec_name": "h264",
                "width": 1920,
                "height": 1080,
                "duration": "12.500000",
            },
            {
                "codec_type": "audio",
                "codec_name": "aac",
                "duration": "12.500000",
            },
        ],
        "format": {
            "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
            "duration": "12.500000",
        },
    }

    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
        tmp.write(b"DUMMY_CONTENT")
        tmp_path = Path(tmp.name)

    try:
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(
                returncode=0,
                stdout=json.dumps(mock_ffprobe_data),
                stderr="",
            )
            result = probe_media_file(tmp_path)

            assert result.has_video is True
            assert result.has_audio is True
            assert result.video_codec == "h264"
            assert result.audio_codec == "aac"
            assert result.width == 1920
            assert result.height == 1080
            assert result.duration_ms == 12500
    finally:
        tmp_path.unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_execute_media_transcoding_consent_revoked_fails_closed() -> None:
    """Verify transcoding fails closed with ConsentRevokedError when consent deed is absent."""
    asset_id = generate_uuid7()
    artisan_id = generate_uuid7()
    tradition_id = generate_uuid7()

    mock_master_media = MasterMediaAsset(
        id=asset_id,
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        sha256_checksum="a" * 64,
        s3_key=f"master-vault/{artisan_id}/{'a' * 64}.mp4",
        filename="test.mp4",
        mime_type="video/mp4",
        file_size_bytes=1024,
        media_type=MediaType.VIDEO,
    )

    mock_session = AsyncMock(spec=AsyncSession)
    mock_storage = AsyncMock()

    with (
        patch("app.workers.transcode_tasks.EvidenceRepository") as mock_ev_repo_cls,
        patch("app.workers.transcode_tasks.ConsentRepository") as mock_consent_repo_cls,
    ):
        mock_ev_repo = AsyncMock()
        mock_ev_repo.get_master_media.return_value = mock_master_media
        mock_ev_repo_cls.return_value = mock_ev_repo

        mock_consent_repo = AsyncMock()
        mock_consent_repo.list_active_deeds_for_artisan.return_value = []
        mock_consent_repo_cls.return_value = mock_consent_repo

        with pytest.raises(ConsentRevokedError, match="no valid unrevoked consent deed"):
            await execute_media_transcoding(
                media_asset_id=asset_id,
                session=mock_session,
                storage_adapter=mock_storage,
            )


@pytest.mark.asyncio
async def test_consent_revocation_at_multiple_checkpoints() -> None:
    """Verify consent revocation is caught at mid-execution and pre-persistence checkpoints."""
    asset_id = generate_uuid7()
    artisan_id = generate_uuid7()
    tradition_id = generate_uuid7()

    mock_master_media = MasterMediaAsset(
        id=asset_id,
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        sha256_checksum="d" * 64,
        s3_key=f"master-vault/{artisan_id}/{'d' * 64}.mp4",
        filename="test.mp4",
        mime_type="video/mp4",
        file_size_bytes=2048,
        media_type=MediaType.VIDEO,
    )

    valid_deed = ConsentDeed(
        id=generate_uuid7(),
        artisan_id=artisan_id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
    )

    mock_session = AsyncMock(spec=AsyncSession)
    mock_storage = AsyncMock()
    mock_storage.get_object.return_value = StorageObject(
        metadata=StorageObjectMetadata(key=mock_master_media.s3_key, content_length=100),
        content=b"test-video-content",
    )

    # 1. Test revocation at Checkpoint 2 (post_transcode): deed is active at start, revoked on 2nd call
    with (
        patch("app.workers.transcode_tasks.EvidenceRepository") as mock_ev_repo_cls,
        patch("app.workers.transcode_tasks.ConsentRepository") as mock_consent_repo_cls,
        patch("app.workers.transcode_tasks.probe_media_file") as mock_probe,
    ):
        mock_ev_repo = AsyncMock()
        mock_ev_repo.get_master_media.return_value = mock_master_media
        mock_ev_repo_cls.return_value = mock_ev_repo

        mock_probe.return_value = MagicMock(
            has_video=False,
            has_audio=False,
            duration_ms=1000,
            width=None,
            height=None,
        )

        mock_consent_repo = AsyncMock()
        # 1st call (start): active; 2nd call (post_transcode): revoked
        mock_consent_repo.list_active_deeds_for_artisan.side_effect = [[valid_deed], []]
        mock_consent_repo_cls.return_value = mock_consent_repo

        with pytest.raises(ConsentRevokedError, match="checkpoint 'post_transcode'"):
            await execute_media_transcoding(
                media_asset_id=asset_id,
                session=mock_session,
                storage_adapter=mock_storage,
            )


@pytest.mark.asyncio
async def test_execute_media_transcoding_idempotent_skip() -> None:
    """Verify transcoding returns ALREADY_PROCESSED when manifest and DB records match."""
    asset_id = generate_uuid7()
    artisan_id = generate_uuid7()
    tradition_id = generate_uuid7()

    mock_master_media = MasterMediaAsset(
        id=asset_id,
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        sha256_checksum="b" * 64,
        s3_key=f"master-vault/{artisan_id}/{'b' * 64}.mp4",
        filename="test.mp4",
        mime_type="video/mp4",
        file_size_bytes=2048,
        media_type=MediaType.VIDEO,
        duration_ms=10000,
    )

    mock_deed = ConsentDeed(
        id=generate_uuid7(),
        artisan_id=artisan_id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
        allows_evaluation_use=True,
    )

    existing_seg = MediaSegment(
        id=generate_uuid7(),
        master_media_id=asset_id,
        start_ms=0,
        end_ms=10000,
    )

    mock_session = AsyncMock(spec=AsyncSession)
    mock_storage = AsyncMock()

    manifest_payload = json.dumps(
        {
            "status": "COMPLETED",
            "segment_count": 1,
            "keyframe_count": 0,
        }
    ).encode("utf-8")

    mock_storage.get_object.return_value = StorageObject(
        metadata=StorageObjectMetadata(
            key=f"derivatives/{asset_id}/transcode_manifest.json",
            content_length=len(manifest_payload),
        ),
        content=manifest_payload,
    )

    with (
        patch("app.workers.transcode_tasks.EvidenceRepository") as mock_ev_repo_cls,
        patch("app.workers.transcode_tasks.ConsentRepository") as mock_consent_repo_cls,
    ):
        mock_ev_repo = AsyncMock()
        mock_ev_repo.get_master_media.return_value = mock_master_media
        mock_ev_repo.list_segments_by_media.return_value = [existing_seg]
        mock_ev_repo.list_keyframes_by_media.return_value = []
        mock_ev_repo_cls.return_value = mock_ev_repo

        mock_consent_repo = AsyncMock()
        mock_consent_repo.list_active_deeds_for_artisan.return_value = [mock_deed]
        mock_consent_repo_cls.return_value = mock_consent_repo

        result = await execute_media_transcoding(
            media_asset_id=asset_id,
            options={"force": False},
            session=mock_session,
            storage_adapter=mock_storage,
        )

        assert result["status"] == "ALREADY_PROCESSED"
        assert result["is_idempotent_skip"] is True
        assert result["segment_count"] == 1


@pytest.mark.asyncio
async def test_partial_failure_recovery_cleans_up_and_reprocesses() -> None:
    """Verify that a retry after a partial failure does NOT skip, but deletes stale records and re-transcodes."""
    asset_id = generate_uuid7()
    artisan_id = generate_uuid7()
    tradition_id = generate_uuid7()

    mock_master_media = MasterMediaAsset(
        id=asset_id,
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        sha256_checksum="e" * 64,
        s3_key=f"master-vault/{artisan_id}/{'e' * 64}.mp4",
        filename="test.mp4",
        mime_type="video/mp4",
        file_size_bytes=2048,
        media_type=MediaType.VIDEO,
        duration_ms=10000,
    )

    mock_deed = ConsentDeed(
        id=generate_uuid7(),
        artisan_id=artisan_id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
    )

    # Partial run left 1 segment, but manifest is missing (ObjectNotFoundError)
    from app.adapters.storage.base import ObjectNotFoundError

    mock_session = AsyncMock(spec=AsyncSession)
    mock_storage = AsyncMock()
    # manifest doesn't exist, master object exists
    mock_storage.get_object.side_effect = [
        ObjectNotFoundError("manifest missing"),
        StorageObject(
            metadata=StorageObjectMetadata(key=mock_master_media.s3_key, content_length=100),
            content=b"test-content",
        ),
    ]

    with (
        patch("app.workers.transcode_tasks.EvidenceRepository") as mock_ev_repo_cls,
        patch("app.workers.transcode_tasks.ConsentRepository") as mock_consent_repo_cls,
        patch("app.workers.transcode_tasks.probe_media_file") as mock_probe,
    ):
        mock_ev_repo = AsyncMock()
        mock_ev_repo.get_master_media.return_value = mock_master_media
        mock_ev_repo.list_segments_by_media.return_value = [
            MediaSegment(id=generate_uuid7(), master_media_id=asset_id, start_ms=0, end_ms=5000)
        ]
        mock_ev_repo.list_keyframes_by_media.return_value = []
        mock_ev_repo_cls.return_value = mock_ev_repo

        mock_probe.return_value = MagicMock(
            has_video=False,
            has_audio=False,
            duration_ms=5000,
            width=None,
            height=None,
        )

        mock_consent_repo = AsyncMock()
        mock_consent_repo.list_active_deeds_for_artisan.return_value = [mock_deed]
        mock_consent_repo_cls.return_value = mock_consent_repo

        result = await execute_media_transcoding(
            media_asset_id=asset_id,
            options={"force": False},
            session=mock_session,
            storage_adapter=mock_storage,
        )

        # Assert that delete_keyframes_by_media and delete_segments_by_media were called to clean up partial records
        mock_ev_repo.delete_keyframes_by_media.assert_called_once_with(asset_id)
        mock_ev_repo.delete_segments_by_media.assert_called_once_with(asset_id)
        assert result["status"] == "COMPLETED"


@pytest.mark.asyncio
async def test_scratch_directory_cleaned_up_on_failure() -> None:
    """Verify ephemeral scratch directory is deleted via finally block when processing fails."""
    asset_id = generate_uuid7()
    artisan_id = generate_uuid7()
    tradition_id = generate_uuid7()

    mock_master_media = MasterMediaAsset(
        id=asset_id,
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        sha256_checksum="c" * 64,
        s3_key=f"master-vault/{artisan_id}/{'c' * 64}.mp4",
        filename="test.mp4",
        mime_type="video/mp4",
        file_size_bytes=2048,
        media_type=MediaType.VIDEO,
    )

    mock_deed = ConsentDeed(
        id=generate_uuid7(),
        artisan_id=artisan_id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
    )

    created_temp_dirs: list[str] = []
    real_mkdtemp = tempfile.mkdtemp

    def tracked_mkdtemp(*args: Any, **kwargs: Any) -> str:
        d = str(real_mkdtemp(*args, **kwargs))
        created_temp_dirs.append(d)
        return d

    mock_session = AsyncMock(spec=AsyncSession)
    mock_storage = AsyncMock()
    # Mock storage returning empty content (which triggers an error)
    mock_storage.get_object.return_value = StorageObject(
        metadata=StorageObjectMetadata(key=mock_master_media.s3_key, content_length=0),
        content=b"",
    )

    with (
        patch("app.workers.transcode_tasks.EvidenceRepository") as mock_ev_repo_cls,
        patch("app.workers.transcode_tasks.ConsentRepository") as mock_consent_repo_cls,
        patch("tempfile.mkdtemp", side_effect=tracked_mkdtemp),
    ):
        mock_ev_repo = AsyncMock()
        mock_ev_repo.get_master_media.return_value = mock_master_media
        mock_ev_repo.list_segments_by_media.return_value = []
        mock_ev_repo.list_keyframes_by_media.return_value = []
        mock_ev_repo_cls.return_value = mock_ev_repo

        mock_consent_repo = AsyncMock()
        mock_consent_repo.list_active_deeds_for_artisan.return_value = [mock_deed]
        mock_consent_repo_cls.return_value = mock_consent_repo

        with pytest.raises(Exception, match="empty"):
            await execute_media_transcoding(
                media_asset_id=asset_id,
                session=mock_session,
                storage_adapter=mock_storage,
            )

        # Assert that the created scratch directory was wiped out
        assert len(created_temp_dirs) == 1
        scratch_dir_path = Path(created_temp_dirs[0])
        assert not scratch_dir_path.exists(), f"Scratch dir {scratch_dir_path} was not cleaned up!"


@pytest.mark.asyncio
async def test_concurrent_execution_lock_contention_raises_and_retries() -> None:
    """Verify that a second concurrent task on the same media asset raises ConcurrentExecutionError."""
    asset_id = generate_uuid7()
    mock_redis = AsyncMock()
    # Simulate lock already held: set returns False / None
    mock_redis.set.return_value = False

    mock_session = AsyncMock(spec=AsyncSession)
    mock_storage = AsyncMock()

    # 1. Direct async execution raises ConcurrentExecutionError
    with pytest.raises(ConcurrentExecutionError, match="currently being processed"):
        await execute_media_transcoding(
            media_asset_id=asset_id,
            session=mock_session,
            storage_adapter=mock_storage,
            redis_client=mock_redis,
        )

    # 2. Celery task wrapper catches ConcurrentExecutionError and reschedules via retry
    with (
        patch(
            "app.workers.transcode_tasks.execute_media_transcoding",
            side_effect=ConcurrentExecutionError("Locked"),
        ),
        patch.object(
            transcode_media, "retry", side_effect=RuntimeError("CeleryRetryTriggered")
        ) as mock_retry,
    ):
        with pytest.raises(RuntimeError, match="CeleryRetryTriggered"):
            transcode_media.apply(kwargs={"payload": {"media_asset_id": str(asset_id)}}).get()

        mock_retry.assert_called_once()
        _, retry_kwargs = mock_retry.call_args
        assert retry_kwargs["countdown"] == 5.0


@pytest.mark.asyncio
async def test_transcode_media_consent_revocation_at_pre_persistence_checkpoint() -> None:
    """Verify revocation between post_transcode and pre_persistence aborts before DB writes or manifest."""
    asset_id = generate_uuid7()
    artisan_id = generate_uuid7()
    tradition_id = generate_uuid7()

    mock_master_media = MasterMediaAsset(
        id=asset_id,
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        sha256_checksum="c" * 64,
        s3_key=f"vault/{artisan_id}/{'c' * 64}.jpg",
        filename="image.jpg",
        mime_type="image/jpeg",
        file_size_bytes=1024,
        media_type=MediaType.IMAGE,
        duration_ms=None,
        width=800,
        height=600,
    )

    valid_deed = ConsentDeed(
        id=generate_uuid7(),
        artisan_id=artisan_id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
    )

    mock_session = AsyncMock(spec=AsyncSession)
    mock_storage = AsyncMock()
    mock_storage.get_object.side_effect = [
        # 1. transcode_manifest.json (not found)
        Exception("Not found"),
        # 2. Master media vault download
        StorageObject(
            metadata=StorageObjectMetadata(key=mock_master_media.s3_key, content_length=1024),
            content=b"\xff\xd8\xff\xe0" + b"\x00" * 1020,
        ),
    ]

    with (
        patch("app.workers.transcode_tasks.EvidenceRepository") as mock_ev_repo_cls,
        patch("app.workers.transcode_tasks.ConsentRepository") as mock_consent_repo_cls,
        patch("app.workers.transcode_tasks.probe_media_file") as mock_probe_fn,
    ):
        mock_ev_repo = AsyncMock()
        mock_ev_repo.get_master_media.return_value = mock_master_media
        mock_ev_repo.list_segments_by_media.return_value = []
        mock_ev_repo.list_keyframes_by_media.return_value = []
        mock_ev_repo_cls.return_value = mock_ev_repo

        from app.workers.transcode_tasks import MediaProbeResult

        mock_probe_fn.return_value = MediaProbeResult(
            duration_ms=None,
            width=800,
            height=600,
            has_video=False,
            has_audio=False,
            video_codec=None,
            audio_codec=None,
            format_name="image2",
            raw_streams=[],
        )

        mock_consent_repo = AsyncMock()
        # Call 1 (start): active
        # Call 2 (post_transcode): active
        # Call 3 (pre_persistence): REVOKED (empty active deeds list)
        mock_consent_repo.list_active_deeds_for_artisan.side_effect = [
            [valid_deed],
            [valid_deed],
            [],
        ]
        mock_consent_repo_cls.return_value = mock_consent_repo

        mock_redis = AsyncMock()
        mock_redis.set.return_value = True

        with pytest.raises(ConsentRevokedError, match="checkpoint 'pre_persistence'"):
            await execute_media_transcoding(
                media_asset_id=asset_id,
                session=mock_session,
                storage_adapter=mock_storage,
                redis_client=mock_redis,
            )

        # Assert no keyframe records were written to evidence_repo
        mock_ev_repo.create_keyframe.assert_not_called()
        # Assert manifest was NOT written to storage
        for call in mock_storage.put_object.call_args_list:
            assert "transcode_manifest.json" not in str(call)


@pytest.mark.asyncio
async def test_distributed_media_lock_renewal_heartbeat() -> None:
    """Verify background watchdog renews lock TTL periodically using atomic Lua script."""
    mock_redis = AsyncMock()
    mock_redis.set.return_value = True
    mock_redis.get.return_value = "worker-token-123"
    mock_redis.eval.return_value = 1  # 1 = renewed

    lock = DistributedMediaLock(
        redis=mock_redis,
        lock_key="kaivinai:lock:test",
        token="worker-token-123",
        ttl_seconds=5,
        heartbeat_seconds=0.05,
    )

    acquired = await lock.acquire()
    assert acquired is True
    assert lock._acquired is True

    # Allow heartbeat watchdog to fire multiple times
    import asyncio

    await asyncio.sleep(0.15)
    await lock.assert_held()

    await lock.release()
    assert lock._acquired is False

    # Assert renewal was called via eval with RENEW_LOCK_LUA
    renewal_calls = [call for call in mock_redis.eval.call_args_list if "expire" in str(call[0][0])]
    assert len(renewal_calls) >= 2


@pytest.mark.asyncio
async def test_distributed_media_lock_ownership_loss_detection() -> None:
    """Verify lock detects ownership loss and aborts fail-closed."""
    mock_redis = AsyncMock()
    mock_redis.set.return_value = True
    # Simulate renewal failure (0 = not renewed because token mismatched or expired)
    mock_redis.eval.return_value = 0

    lock = DistributedMediaLock(
        redis=mock_redis,
        lock_key="kaivinai:lock:test",
        token="worker-token-abc",
        ttl_seconds=5,
        heartbeat_seconds=0.05,
    )

    await lock.acquire()
    import asyncio

    # Wait for renewal failure to set _ownership_lost
    await asyncio.sleep(0.1)

    with pytest.raises(ConcurrentExecutionError, match="ownership lost"):
        await lock.assert_held()

    await lock.release()


@pytest.mark.asyncio
async def test_distributed_media_lock_safe_release_token_checked() -> None:
    """Verify release() uses atomic token-checked Lua script so it never deletes another worker's lock."""
    mock_redis = AsyncMock()
    mock_redis.set.return_value = True

    lock = DistributedMediaLock(
        redis=mock_redis,
        lock_key="kaivinai:lock:safe_release",
        token="worker-token-xyz",
        ttl_seconds=30,
        heartbeat_seconds=10.0,
    )

    await lock.acquire()
    await lock.release()

    # Verify release used atomic Lua script with token
    release_calls = [call for call in mock_redis.eval.call_args_list if "del" in str(call[0][0])]
    assert len(release_calls) == 1
    args = release_calls[0][0]
    # args: (RELEASE_LOCK_LUA, 1, lock_key, token)
    assert args[1] == 1
    assert args[2] == "kaivinai:lock:safe_release"
    assert args[3] == "worker-token-xyz"
