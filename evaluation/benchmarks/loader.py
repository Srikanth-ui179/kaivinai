"""Benchmark dataset ingestion, anti-leakage split validation, and consent verification.

STAGE 18 LIMITATION / CONSENT BOUNDARY:
`load_benchmark_from_jsonl` performs purely offline parsing, syntax validation, and relational
integrity checking. It does NOT assert or guarantee that live PostgreSQL consent deeds exist.
Authoritative consent compliance requires running `verify_dataset_consent_compliance` with
authoritative `ConsentDeed` domain entities or an authoritative verifier callback.
"""

import inspect
import json
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, cast

from app.domain.consent import ConsentDeed
from pydantic import ValidationError

from evaluation.benchmarks.schemas import BenchmarkDataset, BenchmarkSample


class BenchmarkError(Exception):
    """Base exception for benchmark processing errors."""


class BenchmarkFormatError(BenchmarkError):
    """Raised when benchmark JSONL formatting or data schema is invalid."""


class DataLeakageError(BenchmarkError):
    """Raised when anti-leakage grouping invariant is violated across splits."""


class ConsentViolationError(BenchmarkError):
    """Raised when benchmark sample contains data without active EVALUATION_USE consent."""


def load_benchmark_from_jsonl(file_path: Path | str) -> BenchmarkDataset:
    """Ingest a versioned golden benchmark dataset from a JSONL file.

    Format specification:
    - Line 1: Header metadata object containing `dataset_id`, `version`, `name`, `description`.
    - Line 2..N: Individual `BenchmarkSample` objects.
    """
    path = Path(file_path)
    if not path.is_file():
        raise BenchmarkFormatError(f"Benchmark file not found: {path}")

    lines = [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not lines:
        raise BenchmarkFormatError(f"Benchmark file is empty: {path}")

    try:
        header: dict[str, Any] = json.loads(lines[0])
    except json.JSONDecodeError as exc:
        raise BenchmarkFormatError(f"Invalid JSON in benchmark header: {exc}") from exc

    required_header_keys = {"dataset_id", "version", "name", "description"}
    missing_keys = required_header_keys - set(header.keys())
    if missing_keys:
        raise BenchmarkFormatError(
            f"Benchmark header missing required keys: {missing_keys}"
        )

    samples: list[BenchmarkSample] = []
    for line_idx, line in enumerate(lines[1:], start=2):
        try:
            raw_sample = json.loads(line)
            sample = BenchmarkSample.model_validate(raw_sample)
            samples.append(sample)
        except json.JSONDecodeError as exc:
            raise BenchmarkFormatError(
                f"Invalid JSON on line {line_idx}: {exc}"
            ) from exc
        except ValidationError as exc:
            raise BenchmarkFormatError(
                f"Schema validation failure on line {line_idx}: {exc}"
            ) from exc

    return BenchmarkDataset(
        dataset_id=str(header["dataset_id"]),
        version=str(header["version"]),
        name=str(header["name"]),
        description=str(header["description"]),
        samples=samples,
    )


DEFAULT_FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def load_benchmark_suite(
    directory_path: Path | str | None = None,
) -> list[BenchmarkDataset]:
    """Load all golden benchmark datasets from the specified directory."""
    dir_path = Path(directory_path) if directory_path else DEFAULT_FIXTURES_DIR
    if not dir_path.is_dir():
        raise BenchmarkFormatError(
            f"Benchmark fixtures directory not found: {dir_path}"
        )
    datasets: list[BenchmarkDataset] = []
    for file_path in sorted(dir_path.glob("*.jsonl")):
        datasets.append(load_benchmark_from_jsonl(file_path))
    return datasets


def save_benchmark_to_jsonl(dataset: BenchmarkDataset, file_path: Path | str) -> None:
    """Persist a benchmark dataset bundle into standard JSONL format."""
    path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    header = {
        "dataset_id": dataset.dataset_id,
        "version": dataset.version,
        "name": dataset.name,
        "description": dataset.description,
        "total_samples": dataset.total_samples,
    }

    lines: list[str] = [json.dumps(header, ensure_ascii=False)]
    for sample in dataset.samples:
        lines.append(sample.model_dump_json())

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def validate_anti_leakage_split(
    train_dataset: BenchmarkDataset,
    eval_dataset: BenchmarkDataset,
) -> None:
    """Enforce the locked Phase 8 Anti-Leakage Grouped Splitting Invariant.

    Partitions MUST be strictly disjoint at both:
    1. Artisan Profile Level (`artisan_id`)
    2. Recording Session Level (`session_id`)

    No master media recording, session, or artisan may appear across both splits.
    """
    artisan_leakage = train_dataset.artisan_ids & eval_dataset.artisan_ids
    if artisan_leakage:
        raise DataLeakageError(
            f"Anti-leakage violation: {len(artisan_leakage)} artisan(s) found in both splits: "
            f"{[str(a) for a in artisan_leakage]}"
        )

    session_leakage = train_dataset.session_ids & eval_dataset.session_ids
    if session_leakage:
        raise DataLeakageError(
            f"Anti-leakage violation: {len(session_leakage)} recording session(s) found in both splits: "
            f"{[str(s) for s in session_leakage]}"
        )


def verify_dataset_consent_compliance(
    dataset: BenchmarkDataset,
    consent_source: (
        Sequence[ConsentDeed]
        | Callable[[uuid.UUID, uuid.UUID | None], bool]
        | Callable[[uuid.UUID], bool]
    ),
) -> None:
    """Verify that all artisans and master media references possess active EVALUATION_USE consent.

    Fails closed if any artisan or referenced master media asset lacks an active, unrevoked
    consent deed authorizing `allows_evaluation_use = True`.
    """
    if isinstance(consent_source, Sequence) and not callable(consent_source):
        # Index authoritative ConsentDeed records
        artisan_has_consent: set[uuid.UUID] = set()
        media_has_consent: set[uuid.UUID] = set()

        for deed in consent_source:
            if not deed.is_revoked and deed.allows_evaluation_use:
                if deed.media_asset_id is None:
                    artisan_has_consent.add(deed.artisan_id)
                else:
                    media_has_consent.add(deed.media_asset_id)

        for sample in dataset.samples:
            if sample.artisan_id not in artisan_has_consent:
                raise ConsentViolationError(
                    f"Consent policy violation: Artisan {sample.artisan_id} in query {sample.query_id} "
                    "lacks an active, unrevoked ConsentDeed with allows_evaluation_use=True."
                )
            for ref in sample.evidence_references:
                if ref.master_media_id not in media_has_consent:
                    raise ConsentViolationError(
                        f"Consent policy violation: Media asset {ref.master_media_id} in query {sample.query_id} "
                        "lacks an active, unrevoked ConsentDeed with allows_evaluation_use=True."
                    )
    else:
        verifier = consent_source
        sig = inspect.signature(verifier)
        param_count = len(sig.parameters)

        if param_count >= 2:
            v2 = cast(Callable[[uuid.UUID, uuid.UUID | None], bool], verifier)
            for sample in dataset.samples:
                if not v2(sample.artisan_id, None):
                    raise ConsentViolationError(
                        f"Consent policy violation: Artisan {sample.artisan_id} in query {sample.query_id} "
                        "fails authoritative consent verification with allows_evaluation_use=True."
                    )
                for ref in sample.evidence_references:
                    if not v2(sample.artisan_id, ref.master_media_id):
                        raise ConsentViolationError(
                            f"Consent policy violation: Media asset {ref.master_media_id} in query {sample.query_id} "
                            "fails authoritative consent verification with allows_evaluation_use=True."
                        )
        else:
            v1 = cast(Callable[[uuid.UUID], bool], verifier)
            for sample in dataset.samples:
                if not v1(sample.artisan_id):
                    raise ConsentViolationError(
                        f"Consent policy violation: Artisan {sample.artisan_id} in query {sample.query_id} "
                        "fails authoritative consent verification with allows_evaluation_use=True."
                    )
                for ref in sample.evidence_references:
                    if not v1(ref.master_media_id):
                        raise ConsentViolationError(
                            f"Consent policy violation: Media asset {ref.master_media_id} in query {sample.query_id} "
                            "fails authoritative consent verification with allows_evaluation_use=True."
                        )
