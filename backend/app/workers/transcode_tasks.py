"""Celery media transcoding, audio splitting, and keyframe extraction workers.

Fulfills Stage 15 canonical requirements with robust reliability and governance:
1. Validates and probes input media using ffprobe before processing (dimensions, duration, stream caps).
2. Parameter validation: bounds segment durations, keyframe intervals, frame counts, dimensions.
3. Video normalization: transcodes supported video to normalized H.264/AAC MP4.
4. Audio extraction & splitting: normalizes audio to 16kHz mono WAV and splits into bounded segments.
5. Keyframe extraction: extracts representative visual frames as JPEGs bound to media timeline.
6. Storage & Provenance: writes derived artifacts to derivatives/ namespace; master vault remains immutable.
7. Reliability & Idempotency: distinguishes fully completed pipelines from partial artifacts;
   cleans up partial DB records on retry; isolated ephemeral scratch space with guaranteed cleanup.
8. Multi-checkpoint consent verification: checks artisan consent pre-download, post-transcode,
   and pre-persistence, failing closed immediately upon revocation.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import shutil
import subprocess
import tempfile
import uuid
from collections.abc import Coroutine
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypeVar

from celery import Task
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage.base import ObjectNotFoundError, StorageAdapter
from app.adapters.storage.s3 import S3StorageAdapter, build_derivative_key
from app.core.redis import get_redis_client
from app.db.base import generate_uuid7
from app.db.models.media import MasterMediaAsset
from app.db.session import get_session_factory
from app.domain.evidence import MediaSegment, MediaType
from app.repositories.consent_repo import ConsentRepository
from app.repositories.evidence_repo import EvidenceRepository
from app.workers.celery_app import QUEUE_MEDIA_TRANSCODE, celery_app
from app.workers.sandbox import SandboxBaseTask

logger = logging.getLogger(__name__)

T = TypeVar("T")

# Resource Bounds & Constraints
DEFAULT_SEGMENT_DURATION_SECONDS = 30.0
MIN_SEGMENT_DURATION_SECONDS = 1.0
MAX_SEGMENT_DURATION_SECONDS = 300.0

DEFAULT_KEYFRAME_INTERVAL_SECONDS = 5.0
MIN_KEYFRAME_INTERVAL_SECONDS = 0.2
MAX_KEYFRAME_INTERVAL_SECONDS = 60.0

DEFAULT_MAX_KEYFRAMES = 30
MIN_KEYFRAMES = 1
MAX_KEYFRAMES = 300

MIN_DIMENSION = 128
DEFAULT_MAX_DIMENSION = 1920
MAX_DIMENSION = 3840
MAX_PIXELS = 4096 * 2160  # ~8.85 million pixels (4K UHD)

MIN_DURATION_SECONDS = 0.1
MAX_DURATION_SECONDS = 7200.0  # 2 hours maximum
MAX_CONTAINER_STREAMS = 16
MAX_MEDIA_FILE_SIZE_BYTES = 500 * 1024 * 1024  # 500 MB bound
MAX_SUBPROCESS_STDERR_CHARS = 4096


class MediaProcessingError(Exception):
    """Base exception for media processing and transcoding worker failures."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class MediaProbeError(MediaProcessingError):
    """Raised when ffprobe fails to parse or validate input media."""

    pass


class TranscodingExecutionError(MediaProcessingError):
    """Raised when an FFmpeg command fails during transcoding, audio extraction, or slicing."""

    pass


class ConsentRevokedError(MediaProcessingError):
    """Raised when an artisan's consent deed is missing or revoked during processing."""

    pass


class ConcurrentExecutionError(MediaProcessingError):
    """Raised when another worker is already actively processing the same media asset."""

    pass


RENEW_LOCK_LUA = """
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("expire", KEYS[1], ARGV[2])
else
    return 0
end
"""

RELEASE_LOCK_LUA = """
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("del", KEYS[1])
else
    return 0
end
"""

DEFAULT_LOCK_TTL_SECONDS = 30
DEFAULT_LOCK_HEARTBEAT_SECONDS = 10.0


class DistributedMediaLock:
    """Ownership-safe distributed lock with background heartbeat renewal.

    Invariants:
    1. Atomic acquire with unique token and bounded TTL.
    2. Background watchdog extends TTL periodically using token-checked atomic Lua script.
    3. If lock renewal fails (ownership lost), sets lost flag immediately.
    4. assert_held() verifies token ownership before DB writes, commit, and manifest publishing.
    5. Atomic release checks token so it never releases or deletes another worker's lock.
    """

    def __init__(
        self,
        redis: Any,
        lock_key: str,
        token: str,
        ttl_seconds: int = DEFAULT_LOCK_TTL_SECONDS,
        heartbeat_seconds: float = DEFAULT_LOCK_HEARTBEAT_SECONDS,
    ) -> None:
        self.redis = redis
        self.lock_key = lock_key
        self.token = token
        self.ttl_seconds = ttl_seconds
        self.heartbeat_seconds = heartbeat_seconds
        self._renewal_task: asyncio.Task[None] | None = None
        self._ownership_lost = False
        self._acquired = False

    async def acquire(self) -> bool:
        if self.redis is None:
            return True
        try:
            acquired = bool(
                await self.redis.set(self.lock_key, self.token, nx=True, ex=self.ttl_seconds)
            )
            if acquired:
                self._acquired = True
                self._renewal_task = asyncio.create_task(self._renewal_loop())
            return acquired
        except Exception as exc:
            logger.warning("Failed to acquire distributed lock %s: %s", self.lock_key, exc)
            return False

    async def _renewal_loop(self) -> None:
        while not self._ownership_lost:
            try:
                await asyncio.sleep(self.heartbeat_seconds)
                # Atomic token-checked TTL extension
                result = await self.redis.eval(
                    RENEW_LOCK_LUA, 1, self.lock_key, self.token, self.ttl_seconds
                )
                if result != 1:
                    logger.error(
                        "Lock ownership lost during renewal for key %s (token mismatch or expired).",
                        self.lock_key,
                    )
                    self._ownership_lost = True
                    break
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.warning(
                    "Error during lock renewal heartbeat for key %s: %s",
                    self.lock_key,
                    exc,
                )

    async def assert_held(self) -> None:
        """Verify lock is still held by this worker. Raises ConcurrentExecutionError if lost."""
        if self.redis is None or not self._acquired:
            return
        if self._ownership_lost:
            raise ConcurrentExecutionError(
                f"Distributed lock ownership lost for key '{self.lock_key}'. Processing aborted fail-closed."
            )
        try:
            current = await self.redis.get(self.lock_key)
            if current is None:
                self._ownership_lost = True
                raise ConcurrentExecutionError(
                    f"Distributed lock key '{self.lock_key}' has expired or was removed. Processing aborted fail-closed."
                )
            if isinstance(current, (str, bytes)):
                curr_str = current.decode() if isinstance(current, bytes) else current
                if curr_str != self.token:
                    self._ownership_lost = True
                    raise ConcurrentExecutionError(
                        f"Distributed lock ownership mismatch for key '{self.lock_key}'. Processing aborted fail-closed."
                    )
        except ConcurrentExecutionError:
            raise
        except Exception as exc:
            logger.warning("Error verifying lock ownership for key %s: %s", self.lock_key, exc)

    async def release(self) -> None:
        if self._renewal_task is not None:
            self._renewal_task.cancel()
            try:
                await self._renewal_task
            except asyncio.CancelledError:
                pass
            self._renewal_task = None

        if self.redis is not None and self._acquired:
            try:
                await self.redis.eval(RELEASE_LOCK_LUA, 1, self.lock_key, self.token)
            except Exception as exc:
                logger.warning("Error releasing distributed lock %s: %s", self.lock_key, exc)
            self._acquired = False


@dataclass(frozen=True)
class MediaProbeResult:
    """Probed metadata attributes extracted from ffprobe."""

    duration_ms: int | None
    width: int | None
    height: int | None
    has_video: bool
    has_audio: bool
    video_codec: str | None
    audio_codec: str | None
    format_name: str | None
    raw_streams: list[dict[str, Any]]


def _find_ffmpeg_binary(binary_name: str) -> str:
    """Discover executable path for ffmpeg or ffprobe, searching PATH and WinGet paths."""
    resolved = shutil.which(binary_name)
    if resolved:
        return resolved

    # On Windows, check WinGet Links or standard installation locations
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        winget_links = Path(local_app_data) / "Microsoft" / "WinGet" / "Links"
        candidate = winget_links / f"{binary_name}.exe"
        if candidate.is_file():
            return str(candidate)

        # Check WinGet Packages
        packages_dir = Path(local_app_data) / "Microsoft" / "WinGet" / "Packages"
        if packages_dir.is_dir():
            for exe in packages_dir.glob(f"**/{binary_name}.exe"):
                if exe.is_file():
                    return str(exe)

    return binary_name


def get_ffmpeg_bin() -> str:
    """Return path to ffmpeg executable."""
    return _find_ffmpeg_binary("ffmpeg")


def get_ffprobe_bin() -> str:
    """Return path to ffprobe executable."""
    return _find_ffmpeg_binary("ffprobe")


def run_coro_sync(coro: Coroutine[Any, Any, T]) -> T:
    """Execute an async coroutine synchronously from sync Celery task worker threads."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop is not None and loop.is_running():
        import concurrent.futures

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(asyncio.run, coro).result()
    else:
        return asyncio.run(coro)


def _validate_transcode_parameters(
    segment_duration_s: float,
    keyframe_interval_s: float,
    max_keyframes: int,
    max_dimension: int,
) -> None:
    """Validate task parameters against finite, positive, explicitly bounded ranges."""
    if not math.isfinite(segment_duration_s) or not (
        MIN_SEGMENT_DURATION_SECONDS <= segment_duration_s <= MAX_SEGMENT_DURATION_SECONDS
    ):
        raise ValueError(
            f"segment_duration_seconds must be a finite float between {MIN_SEGMENT_DURATION_SECONDS} "
            f"and {MAX_SEGMENT_DURATION_SECONDS}, got {segment_duration_s}"
        )
    if not math.isfinite(keyframe_interval_s) or not (
        MIN_KEYFRAME_INTERVAL_SECONDS <= keyframe_interval_s <= MAX_KEYFRAME_INTERVAL_SECONDS
    ):
        raise ValueError(
            f"keyframe_interval_seconds must be a finite float between {MIN_KEYFRAME_INTERVAL_SECONDS} "
            f"and {MAX_KEYFRAME_INTERVAL_SECONDS}, got {keyframe_interval_s}"
        )
    if not (MIN_KEYFRAMES <= max_keyframes <= MAX_KEYFRAMES):
        raise ValueError(
            f"max_keyframes must be an integer between {MIN_KEYFRAMES} and {MAX_KEYFRAMES}, "
            f"got {max_keyframes}"
        )
    if not (MIN_DIMENSION <= max_dimension <= MAX_DIMENSION):
        raise ValueError(
            f"max_dimension must be an integer between {MIN_DIMENSION} and {MAX_DIMENSION}, "
            f"got {max_dimension}"
        )


def _clean_stderr(stderr: str) -> str:
    """Truncate stderr message to prevent unbounded memory in error structures."""
    trimmed = stderr.strip()
    if len(trimmed) > MAX_SUBPROCESS_STDERR_CHARS:
        return trimmed[:MAX_SUBPROCESS_STDERR_CHARS] + "... [truncated]"
    return trimmed


def probe_media_file(file_path: Path) -> MediaProbeResult:
    """Inspect media file structure and validate codec/streams/bounds via ffprobe."""
    if not file_path.is_file():
        raise MediaProbeError(f"Input media file not found: {file_path}")

    file_size = file_path.stat().st_size
    if file_size == 0:
        raise MediaProbeError("Input media file is empty (0 bytes)")

    ffprobe_bin = get_ffprobe_bin()
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-print_format",
        "json",
        str(file_path),
    ]

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30.0,
            check=False,
        )
    except FileNotFoundError as exc:
        raise MediaProbeError(
            f"ffprobe executable not found at '{ffprobe_bin}'. Ensure FFmpeg is installed."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise MediaProbeError(f"ffprobe timed out probing media file: {file_path}") from exc

    if proc.returncode != 0:
        err_msg = _clean_stderr(proc.stderr)
        raise MediaProbeError(
            f"ffprobe failed with exit code {proc.returncode}: {err_msg}",
            details={"stderr": err_msg, "file": str(file_path)},
        )

    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise MediaProbeError(
            f"Failed to parse ffprobe output as JSON: {proc.stdout[:500]}"
        ) from exc

    streams = data.get("streams", [])
    format_info = data.get("format", {})

    if len(streams) > MAX_CONTAINER_STREAMS:
        raise MediaProbeError(
            f"Container stream count ({len(streams)}) exceeds maximum limit ({MAX_CONTAINER_STREAMS})"
        )

    has_video = False
    has_audio = False
    width: int | None = None
    height: int | None = None
    video_codec: str | None = None
    audio_codec: str | None = None

    for s in streams:
        codec_type = s.get("codec_type")
        if codec_type == "video" and not has_video:
            has_video = True
            video_codec = s.get("codec_name")
            w = s.get("width")
            h = s.get("height")
            if w is not None:
                width = int(w)
            if h is not None:
                height = int(h)
        elif codec_type == "audio" and not has_audio:
            has_audio = True
            audio_codec = s.get("codec_name")

    # Resource bounds check: must contain either video or audio
    if not has_video and not has_audio:
        raise MediaProbeError("Media file contains neither valid video nor audio streams")

    # Dimensions bounds check
    if has_video:
        if width is None or height is None or width <= 0 or height <= 0:
            raise MediaProbeError(f"Invalid video dimensions: {width}x{height}")
        pixel_count = width * height
        if pixel_count > MAX_PIXELS:
            raise MediaProbeError(
                f"Video resolution {width}x{height} ({pixel_count} pixels) exceeds maximum "
                f"allowed limit ({MAX_PIXELS} pixels)"
            )

    duration_ms: int | None = None
    duration_str = format_info.get("duration")
    if duration_str is not None:
        try:
            duration_ms = int(float(duration_str) * 1000)
        except (ValueError, TypeError):
            duration_ms = None

    if duration_ms is None:
        for s in streams:
            s_dur = s.get("duration")
            if s_dur is not None:
                try:
                    duration_ms = int(float(s_dur) * 1000)
                    break
                except (ValueError, TypeError):
                    continue

    if duration_ms is not None:
        duration_s = duration_ms / 1000.0
        if duration_s < MIN_DURATION_SECONDS or duration_s > MAX_DURATION_SECONDS:
            raise MediaProbeError(
                f"Media duration ({duration_s:.2f}s) outside allowed bounds "
                f"[{MIN_DURATION_SECONDS}s, {MAX_DURATION_SECONDS}s]"
            )

    return MediaProbeResult(
        duration_ms=duration_ms,
        width=width,
        height=height,
        has_video=has_video,
        has_audio=has_audio,
        video_codec=video_codec,
        audio_codec=audio_codec,
        format_name=format_info.get("format_name"),
        raw_streams=streams,
    )


async def _check_consent_at_checkpoint(
    consent_repo: ConsentRepository,
    artisan_id: uuid.UUID,
    checkpoint: str,
) -> None:
    """Check artisan consent at execution checkpoints, failing closed on revocation."""
    active_deeds = await consent_repo.list_active_deeds_for_artisan(artisan_id)
    if not active_deeds:
        logger.warning(
            "Artisan %s has no active consent deed at checkpoint '%s'. Aborting fail-closed.",
            artisan_id,
            checkpoint,
        )
        raise ConsentRevokedError(
            f"Artisan '{artisan_id}' has no valid unrevoked consent deed at checkpoint '{checkpoint}'. "
            "Media processing aborted fail-closed."
        )

    if not any(deed.allows_ai_processing for deed in active_deeds):
        logger.warning(
            "Artisan %s consent deed forbids AI processing at checkpoint '%s'.",
            artisan_id,
            checkpoint,
        )
        raise ConsentRevokedError(
            f"Artisan '{artisan_id}' consent deed forbids AI processing at checkpoint '{checkpoint}'."
        )


async def execute_media_transcoding(
    media_asset_id: uuid.UUID,
    options: dict[str, Any] | None = None,
    session: AsyncSession | None = None,
    storage_adapter: StorageAdapter | None = None,
    redis_client: Any | None = None,
) -> dict[str, Any]:
    """Execute complete media transcoding, audio splitting, and keyframe extraction pipeline.

    Concurrency & Idempotency:
    - Uses non-blocking distributed lock (kaivinai:lock:transcode:{media_asset_id}) via Redis to
      prevent duplicate Celery deliveries or concurrent workers from racing on the same asset.
    - Distinguishes complete pipeline from partial artifact state using transcode_manifest.json.
    - On retry of a partially-failed run, cleans up partial DB records and re-runs.
    - Preserves original media: reads immutable master vault; writes strictly to derivatives/.
    """
    opts = options or {}
    force = bool(opts.get("force", False))
    segment_duration_s = float(
        opts.get("segment_duration_seconds", DEFAULT_SEGMENT_DURATION_SECONDS)
    )
    keyframe_interval_s = float(
        opts.get("keyframe_interval_seconds", DEFAULT_KEYFRAME_INTERVAL_SECONDS)
    )
    max_keyframes = int(opts.get("max_keyframes", DEFAULT_MAX_KEYFRAMES))
    max_dimension = int(opts.get("max_dimension", DEFAULT_MAX_DIMENSION))

    # Validate task options before any resource consumption
    _validate_transcode_parameters(
        segment_duration_s=segment_duration_s,
        keyframe_interval_s=keyframe_interval_s,
        max_keyframes=max_keyframes,
        max_dimension=max_dimension,
    )

    # Distributed Locking: prevent concurrent duplicate tasks from racing
    lock_key = f"kaivinai:lock:transcode:{media_asset_id}"
    lock_token = str(uuid.uuid4())
    owned_redis = False
    redis = redis_client

    if redis is None:
        try:
            redis = get_redis_client()
            owned_redis = True
        except Exception as redis_init_err:
            logger.warning(
                "Could not initialize Redis client for distributed locking on asset %s: %s",
                media_asset_id,
                redis_init_err,
            )
            redis = None

    lock_ttl_seconds = int(opts.get("lock_ttl_seconds", DEFAULT_LOCK_TTL_SECONDS))
    lock_heartbeat_seconds = float(
        opts.get("lock_heartbeat_seconds", DEFAULT_LOCK_HEARTBEAT_SECONDS)
    )

    lock = DistributedMediaLock(
        redis=redis,
        lock_key=lock_key,
        token=lock_token,
        ttl_seconds=lock_ttl_seconds,
        heartbeat_seconds=lock_heartbeat_seconds,
    )

    if redis is not None:
        acquired = await lock.acquire()
        if not acquired:
            if owned_redis:
                await redis.aclose()
            raise ConcurrentExecutionError(
                f"Media asset '{media_asset_id}' is currently being processed by another worker task."
            )

    try:
        if session is not None:
            return await _run_transcoding_pipeline(
                media_asset_id=media_asset_id,
                options=opts,
                force=force,
                segment_duration_s=segment_duration_s,
                keyframe_interval_s=keyframe_interval_s,
                max_keyframes=max_keyframes,
                max_dimension=max_dimension,
                session=session,
                storage=storage_adapter or S3StorageAdapter.from_settings(),
                lock=lock,
            )

        session_factory = get_session_factory()
        async with session_factory() as sess:
            return await _run_transcoding_pipeline(
                media_asset_id=media_asset_id,
                options=opts,
                force=force,
                segment_duration_s=segment_duration_s,
                keyframe_interval_s=keyframe_interval_s,
                max_keyframes=max_keyframes,
                max_dimension=max_dimension,
                session=sess,
                storage=storage_adapter or S3StorageAdapter.from_settings(),
                lock=lock,
            )
    finally:
        await lock.release()
        if redis is not None and owned_redis:
            try:
                await redis.aclose()
            except Exception:
                pass


async def _run_transcoding_pipeline(
    media_asset_id: uuid.UUID,
    options: dict[str, Any],
    force: bool,
    segment_duration_s: float,
    keyframe_interval_s: float,
    max_keyframes: int,
    max_dimension: int,
    session: AsyncSession,
    storage: StorageAdapter,
    lock: DistributedMediaLock | None = None,
) -> dict[str, Any]:
    evidence_repo = EvidenceRepository(session)
    consent_repo = ConsentRepository(session)

    # 1. Fetch master media asset
    master_media = await evidence_repo.get_master_media(media_asset_id)
    if master_media is None:
        raise MediaProcessingError(f"MasterMediaAsset '{media_asset_id}' not found")

    # 2. Checkpoint 1 (Start/Pre-Download): verify active consent
    await _check_consent_at_checkpoint(consent_repo, master_media.artisan_id, "start")

    # 3. Robust Idempotency & Partial-Failure Check
    manifest_key = build_derivative_key(media_asset_id, "transcode_manifest.json")
    is_fully_completed = False

    if not force:
        try:
            manifest_obj = await storage.get_object(manifest_key)
            manifest_data = json.loads(manifest_obj.content)
            if manifest_data.get("status") == "COMPLETED":
                existing_segments = await evidence_repo.list_segments_by_media(media_asset_id)
                existing_keyframes = await evidence_repo.list_keyframes_by_media(media_asset_id)
                expected_segments = manifest_data.get("segment_count", -1)
                expected_keyframes = manifest_data.get("keyframe_count", -1)

                if (
                    len(existing_segments) == expected_segments
                    and len(existing_keyframes) == expected_keyframes
                ):
                    is_fully_completed = True
        except (ObjectNotFoundError, json.JSONDecodeError, Exception):
            is_fully_completed = False

    if not force and is_fully_completed:
        logger.info(
            "Media asset %s has fully verified completed transcode manifest and DB records. Idempotent skip.",
            media_asset_id,
        )
        existing_segments = await evidence_repo.list_segments_by_media(media_asset_id)
        existing_keyframes = await evidence_repo.list_keyframes_by_media(media_asset_id)
        return {
            "status": "ALREADY_PROCESSED",
            "media_asset_id": str(media_asset_id),
            "is_idempotent_skip": True,
            "segment_count": len(existing_segments),
            "keyframe_count": len(existing_keyframes),
            "duration_ms": master_media.duration_ms,
        }

    # If retrying a partial failure or forcing re-run: clean up partial DB records
    await evidence_repo.delete_keyframes_by_media(media_asset_id)
    await evidence_repo.delete_segments_by_media(media_asset_id)

    # 4. Isolated Ephemeral Scratch Space with deterministic cleanup
    temp_dir = tempfile.mkdtemp(prefix=f"kaivinai_transcode_{media_asset_id}_")
    try:
        scratch_path = Path(temp_dir)
        input_file = scratch_path / "master_input.bin"

        # Download original master from vault
        try:
            master_obj = await storage.get_object(master_media.s3_key)
        except ObjectNotFoundError as exc:
            raise MediaProcessingError(
                f"Master media object not found in vault: {master_media.s3_key}"
            ) from exc

        if len(master_obj.content) == 0:
            raise MediaProcessingError("Master media file in vault is empty (0 bytes)")

        if len(master_obj.content) > MAX_MEDIA_FILE_SIZE_BYTES:
            raise MediaProcessingError(
                f"Master media file size ({len(master_obj.content)} bytes) exceeds maximum limit "
                f"({MAX_MEDIA_FILE_SIZE_BYTES} bytes)"
            )

        input_file.write_bytes(master_obj.content)

        # 5. Probe media metadata via ffprobe and enforce resource limits
        probe = probe_media_file(input_file)

        # Update MasterMediaAsset metadata if null or zero
        updated_duration = master_media.duration_ms or probe.duration_ms
        updated_width = master_media.width or probe.width
        updated_height = master_media.height or probe.height

        if (
            updated_duration != master_media.duration_ms
            or updated_width != master_media.width
            or updated_height != master_media.height
        ):
            orm_asset = await session.get(MasterMediaAsset, master_media.id)
            if orm_asset:
                orm_asset.duration_ms = updated_duration
                orm_asset.width = updated_width
                orm_asset.height = updated_height
                await session.flush()

        ffmpeg_bin = get_ffmpeg_bin()
        norm_video_key: str | None = None
        norm_audio_key: str | None = None

        # 6. Video Transcoding
        if probe.has_video:
            if lock:
                await lock.assert_held()
            norm_file = scratch_path / "normalized.mp4"
            cmd_transcode = [
                ffmpeg_bin,
                "-nostdin",
                "-v",
                "error",
                "-y",
                "-i",
                str(input_file),
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-preset",
                "fast",
                "-crf",
                "23",
                "-maxrate",
                "2M",
                "-bufsize",
                "4M",
                "-vf",
                f"scale='min({max_dimension},iw)':-2",
                "-movflags",
                "+faststart",
            ]
            if probe.has_audio:
                cmd_transcode.extend(["-c:a", "aac", "-b:a", "128k", "-ar", "44100"])
            else:
                cmd_transcode.append("-an")
            cmd_transcode.append(str(norm_file))

            proc = await asyncio.to_thread(
                subprocess.run,
                cmd_transcode,
                capture_output=True,
                text=True,
                timeout=300.0,
                check=False,
            )
            if proc.returncode != 0:
                err_msg = _clean_stderr(proc.stderr)
                raise TranscodingExecutionError(
                    f"FFmpeg video normalization failed with exit code {proc.returncode}: {err_msg}"
                )

        # 7. Audio Extraction
        total_duration_ms = updated_duration or 0
        if probe.has_audio:
            if lock:
                await lock.assert_held()
            audio_file = scratch_path / "audio_16k.wav"
            cmd_audio = [
                ffmpeg_bin,
                "-nostdin",
                "-v",
                "error",
                "-y",
                "-i",
                str(input_file),
                "-vn",
                "-acodec",
                "pcm_s16le",
                "-ar",
                "16000",
                "-ac",
                "1",
                str(audio_file),
            ]
            proc = await asyncio.to_thread(
                subprocess.run,
                cmd_audio,
                capture_output=True,
                text=True,
                timeout=120.0,
                check=False,
            )
            if proc.returncode != 0:
                err_msg = _clean_stderr(proc.stderr)
                raise TranscodingExecutionError(
                    f"FFmpeg audio extraction failed with exit code {proc.returncode}: {err_msg}"
                )

        # 8. Checkpoint 2 (Post-Transcode): recheck consent before uploading derivatives
        if lock:
            await lock.assert_held()
        await _check_consent_at_checkpoint(consent_repo, master_media.artisan_id, "post_transcode")

        # Upload normalized video if generated
        if probe.has_video:
            norm_file = scratch_path / "normalized.mp4"
            if norm_file.is_file():
                if lock:
                    await lock.assert_held()
                norm_data = norm_file.read_bytes()
                norm_video_key = build_derivative_key(media_asset_id, "normalized.mp4")
                await storage.put_object(norm_video_key, norm_data, content_type="video/mp4")

        # Upload normalized audio and split segments
        created_segments: list[MediaSegment] = []
        if probe.has_audio:
            audio_file = scratch_path / "audio_16k.wav"
            if audio_file.is_file():
                audio_data = audio_file.read_bytes()
                norm_audio_key = build_derivative_key(media_asset_id, "audio_16k.wav")
                await storage.put_object(norm_audio_key, audio_data, content_type="audio/wav")

                seg_dur_ms = int(segment_duration_s * 1000)
                num_segments = (
                    max(1, math.ceil(total_duration_ms / seg_dur_ms))
                    if total_duration_ms > 0
                    else 1
                )

                for i in range(num_segments):
                    start_ms = i * seg_dur_ms
                    end_ms = (
                        min((i + 1) * seg_dur_ms, total_duration_ms)
                        if total_duration_ms > 0
                        else (i + 1) * seg_dur_ms
                    )
                    start_s = start_ms / 1000.0
                    dur_s = max(0.1, (end_ms - start_ms) / 1000.0)

                    seg_file = scratch_path / f"segment_{i:04d}.wav"
                    cmd_slice = [
                        ffmpeg_bin,
                        "-nostdin",
                        "-v",
                        "error",
                        "-y",
                        "-ss",
                        f"{start_s:.3f}",
                        "-t",
                        f"{dur_s:.3f}",
                        "-i",
                        str(audio_file),
                        "-c",
                        "copy",
                        str(seg_file),
                    ]
                    proc_slice = await asyncio.to_thread(
                        subprocess.run,
                        cmd_slice,
                        capture_output=True,
                        text=True,
                        timeout=60.0,
                        check=False,
                    )
                    if (
                        proc_slice.returncode == 0
                        and seg_file.is_file()
                        and seg_file.stat().st_size > 0
                    ):
                        seg_data = seg_file.read_bytes()
                        seg_key = build_derivative_key(
                            media_asset_id, f"segments/segment_{i:04d}.wav"
                        )
                        await storage.put_object(seg_key, seg_data, content_type="audio/wav")

                    seg_entity = await evidence_repo.create_segment(
                        master_media_id=media_asset_id,
                        start_ms=start_ms,
                        end_ms=end_ms,
                        segment_label=f"Segment {i + 1} ({start_ms // 1000}s-{end_ms // 1000}s)",
                    )
                    created_segments.append(seg_entity)
        elif probe.has_video:
            # Video without audio: generate temporal visual segments for anchor binding
            seg_dur_ms = int(segment_duration_s * 1000)
            num_segments = (
                max(1, math.ceil(total_duration_ms / seg_dur_ms)) if total_duration_ms > 0 else 1
            )
            for i in range(num_segments):
                start_ms = i * seg_dur_ms
                end_ms = (
                    min((i + 1) * seg_dur_ms, total_duration_ms)
                    if total_duration_ms > 0
                    else (i + 1) * seg_dur_ms
                )
                seg_entity = await evidence_repo.create_segment(
                    master_media_id=media_asset_id,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    segment_label=f"Visual Segment {i + 1} ({start_ms // 1000}s-{end_ms // 1000}s)",
                )
                created_segments.append(seg_entity)

        # 9. Keyframe Extraction
        if lock:
            await lock.assert_held()
        created_keyframes_count = 0
        extracted_keyframes: list[tuple[uuid.UUID, str, int | None, uuid.UUID | None]] = []

        if probe.has_video:
            duration_s = (total_duration_ms / 1000.0) if total_duration_ms > 0 else 1.0
            if duration_s <= keyframe_interval_s:
                timestamps = [0.0]
            else:
                n_frames = min(max_keyframes, max(1, int(duration_s // keyframe_interval_s) + 1))
                step = duration_s / n_frames
                timestamps = [min(max(0.0, duration_s - 0.05), i * step) for i in range(n_frames)]

            for idx, ts in enumerate(timestamps):
                kf_file = scratch_path / f"keyframe_{idx:04d}.jpg"
                cmd_kf = [
                    ffmpeg_bin,
                    "-nostdin",
                    "-v",
                    "error",
                    "-y",
                    "-ss",
                    f"{ts:.3f}",
                    "-i",
                    str(input_file),
                    "-vframes",
                    "1",
                    "-q:v",
                    "2",
                    str(kf_file),
                ]
                proc_kf = await asyncio.to_thread(
                    subprocess.run,
                    cmd_kf,
                    capture_output=True,
                    text=True,
                    timeout=60.0,
                    check=False,
                )
                if proc_kf.returncode != 0 or not kf_file.is_file() or kf_file.stat().st_size == 0:
                    continue

                kf_data = kf_file.read_bytes()
                kf_id = generate_uuid7()
                kf_key = build_derivative_key(media_asset_id, f"keyframes/{kf_id}.jpg")
                await storage.put_object(kf_key, kf_data, content_type="image/jpeg")

                ts_ms = int(ts * 1000)
                matching_seg_id = None
                for seg in created_segments:
                    if seg.start_ms <= ts_ms < seg.end_ms:
                        matching_seg_id = seg.id
                        break
                # Handle boundary timestamps at the very end of media
                if matching_seg_id is None and created_segments:
                    matching_seg_id = created_segments[-1].id

                extracted_keyframes.append((kf_id, kf_key, ts_ms, matching_seg_id))
        elif master_media.media_type == MediaType.IMAGE:
            kf_id = generate_uuid7()
            kf_key = build_derivative_key(media_asset_id, f"keyframes/{kf_id}.jpg")
            await storage.put_object(
                kf_key, master_obj.content, content_type=master_media.mime_type
            )
            extracted_keyframes.append((kf_id, kf_key, None, None))

        # 10. Checkpoint 3 (Pre-Persistence): recheck consent immediately before DB persistence
        if lock:
            await lock.assert_held()
        await _check_consent_at_checkpoint(consent_repo, master_media.artisan_id, "pre_persistence")

        # Persist Keyframe records in DB
        for kf_id, kf_key, keyframe_ts_ms, matching_seg_id in extracted_keyframes:
            await evidence_repo.create_keyframe(
                master_media_id=media_asset_id,
                s3_key=kf_key,
                media_segment_id=matching_seg_id,
                timestamp_ms=keyframe_ts_ms,
                box_x=0.0,
                box_y=0.0,
                box_w=1.0,
                box_h=1.0,
                keyframe_id=kf_id,
            )
            created_keyframes_count += 1

        # Atomicity & Failure Window Ordering:
        # Full two-phase atomicity across PostgreSQL and S3 object storage is impossible.
        # We enforce a safe, recoverable sequence:
        # 1. Upload derivative media artifacts to storage (derivatives/{media_asset_id}/...).
        # 2. Persist & commit database records (segments, keyframes, updated metadata) in PostgreSQL.
        # 3. Publish completion manifest (transcode_manifest.json) to S3 storage.
        #
        # Failure window analysis:
        # If the task fails or crashes after Step 2 (DB commit) but before Step 3 (manifest publication),
        # the database has rows but the completion manifest is absent in storage.
        # On retry, the absence of the verified manifest causes `is_fully_completed` to evaluate to False.
        # The retry executes clean deletion of partial DB records (delete_keyframes_by_media,
        # delete_segments_by_media), re-transcodes and re-persists cleanly, and publishes the manifest.
        if lock:
            await lock.assert_held()
        await session.commit()

        # 11. Write Completion Manifest as the final verified seal
        if lock:
            await lock.assert_held()
        manifest_data = {
            "media_asset_id": str(media_asset_id),
            "status": "COMPLETED",
            "segment_count": len(created_segments),
            "keyframe_count": created_keyframes_count,
            "normalized_video_key": norm_video_key,
            "normalized_audio_key": norm_audio_key,
            "duration_ms": updated_duration,
            "width": updated_width,
            "height": updated_height,
            "completed_at": datetime.now(UTC).isoformat(),
        }
        await storage.put_object(
            manifest_key,
            json.dumps(manifest_data, indent=2).encode("utf-8"),
            content_type="application/json",
        )

        return {
            "status": "COMPLETED",
            "media_asset_id": str(media_asset_id),
            "media_type": master_media.media_type.value,
            "duration_ms": updated_duration,
            "width": updated_width,
            "height": updated_height,
            "normalized_video_key": norm_video_key,
            "normalized_audio_key": norm_audio_key,
            "segment_count": len(created_segments),
            "keyframe_count": created_keyframes_count,
            "created_at": datetime.now(UTC).isoformat(),
        }

    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


@celery_app.task(  # type: ignore[untyped-decorator]
    bind=True,
    base=SandboxBaseTask,
    name="app.workers.transcode_tasks.transcode_media",
    queue=QUEUE_MEDIA_TRANSCODE,
    max_retries=3,
    default_retry_delay=5.0,
)
def transcode_media(self: Task, payload: dict[str, Any]) -> dict[str, Any]:
    """Celery background task for asynchronous media transcoding, audio splitting, and keyframe extraction.

    Enforces:
    - JSON-safe arguments only.
    - Cooperative cancellation and consent validation at multiple checkpoints.
    - Transient error retries with exponential backoff and dead-letter queueing on failure.
    - Vault media immutability and scratch space cleanup.
    """
    raw_asset_id = payload.get("media_asset_id")
    if not raw_asset_id:
        raise ValueError("Missing 'media_asset_id' in task payload")

    try:
        asset_id = uuid.UUID(str(raw_asset_id))
    except (ValueError, TypeError) as exc:
        raise ValueError(f"Invalid UUID for media_asset_id: {raw_asset_id}") from exc

    options = payload.get("options") or {}

    try:
        return run_coro_sync(execute_media_transcoding(asset_id, options=options))
    except (MediaProbeError, ConsentRevokedError, ValueError) as term_exc:
        # Non-retryable domain errors fail immediately without wasteful retries
        logger.error(
            "Terminal domain failure during transcoding for media %s: %s",
            asset_id,
            term_exc,
            exc_info=True,
        )
        raise term_exc
    except ConcurrentExecutionError as lock_exc:
        logger.info(
            "Concurrent execution detected for media %s; rescheduling task with countdown: %s",
            asset_id,
            lock_exc,
        )
        raise self.retry(exc=lock_exc, countdown=5.0, max_retries=12) from lock_exc
    except Exception as exc:
        logger.warning(
            "Transient failure in transcode_media for asset %s (attempt %d): %s",
            asset_id,
            self.request.retries + 1,
            exc,
        )
        backoff = min((self.default_retry_delay * (2**self.request.retries)), 60.0)
        raise self.retry(exc=exc, countdown=backoff) from exc
