"""Unit tests for Stage 18 benchmark dataset loading, validation, and anti-leakage splitting."""

import tempfile
import uuid
from pathlib import Path

import pytest
from evaluation.benchmarks.loader import (
    BenchmarkFormatError,
    DataLeakageError,
    load_benchmark_from_jsonl,
    save_benchmark_to_jsonl,
    validate_anti_leakage_split,
)
from evaluation.benchmarks.schemas import (
    BenchmarkDataset,
    BenchmarkSample,
    GoldEvidenceReference,
    GoldProposition,
)

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent


def test_load_thanjavur_craft_benchmark_v1() -> None:
    """Verify golden Thanjavur craft benchmark fixture loads and validates properly."""
    fixture_path = (
        REPO_ROOT / "evaluation" / "benchmarks" / "fixtures" / "thanjavur_craft_benchmark_v1.jsonl"
    )
    assert fixture_path.is_file(), f"Benchmark fixture missing: {fixture_path}"

    dataset = load_benchmark_from_jsonl(fixture_path)
    assert dataset.dataset_id == "bench_thanjavur_craft_v1"
    assert dataset.version == "1.0.0"
    assert dataset.total_samples == 4
    assert len(dataset.artisan_ids) == 3
    assert len(dataset.session_ids) == 3

    # Sample 1: Doll balancing
    s1 = dataset.samples[0]
    assert "தஞ்சாவூர் தலையாட்டி பொம்மையின்" in s1.query_text
    assert s1.language == "ta"
    assert len(s1.positive_claim_ids) == 2
    assert len(s1.negative_claim_ids) == 1
    assert len(s1.propositions) == 2
    assert not s1.expected_abstention

    # Sample 3: Abstention sample
    s3 = dataset.samples[2]
    assert s3.expected_abstention is True
    assert s3.abstention_category == "OUT_OF_DOMAIN"
    assert len(s3.positive_claim_ids) == 0


def test_benchmark_roundtrip_save_and_load() -> None:
    """Verify dataset serialization and deserialization preserves all fields verbatim."""
    sample = BenchmarkSample(
        query_id=uuid.uuid4(),
        query_text="Sample craft query",
        language="en",
        craft_tradition_id=uuid.uuid4(),
        artisan_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        positive_claim_ids=[uuid.uuid4()],
        expected_abstention=False,
    )
    dataset = BenchmarkDataset(
        dataset_id="test_ds_v1",
        version="0.1.0",
        name="Test Benchmark",
        description="Testing serialization",
        samples=[sample],
    )

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_file = Path(tmp_dir) / "test_benchmark.jsonl"
        save_benchmark_to_jsonl(dataset, tmp_file)
        loaded = load_benchmark_from_jsonl(tmp_file)

        assert loaded.dataset_id == dataset.dataset_id
        assert loaded.version == dataset.version
        assert loaded.total_samples == 1
        assert loaded.samples[0].query_id == sample.query_id
        assert loaded.samples[0].query_text == sample.query_text


def test_load_benchmark_error_handling() -> None:
    """Verify BenchmarkFormatError on missing or invalid files."""
    with pytest.raises(BenchmarkFormatError, match="not found"):
        load_benchmark_from_jsonl(Path("nonexistent/benchmark.jsonl"))

    with tempfile.TemporaryDirectory() as tmp_dir:
        # Empty file
        empty_file = Path(tmp_dir) / "empty.jsonl"
        empty_file.write_text("", encoding="utf-8")
        with pytest.raises(BenchmarkFormatError, match="empty"):
            load_benchmark_from_jsonl(empty_file)

        # Corrupt header
        bad_header_file = Path(tmp_dir) / "bad_header.jsonl"
        bad_header_file.write_text("{not valid json}\n", encoding="utf-8")
        with pytest.raises(BenchmarkFormatError, match="Invalid JSON"):
            load_benchmark_from_jsonl(bad_header_file)


def test_anti_leakage_session_overlap_detected() -> None:
    """Verify DataLeakageError is raised if distinct artisans share a recording session."""
    artisan_1 = uuid.uuid4()
    artisan_2 = uuid.uuid4()
    shared_session = uuid.uuid4()

    s1 = BenchmarkSample(
        query_id=uuid.uuid4(),
        query_text="Query 1",
        craft_tradition_id=uuid.uuid4(),
        artisan_id=artisan_1,
        session_id=shared_session,
    )
    s2 = BenchmarkSample(
        query_id=uuid.uuid4(),
        query_text="Query 2",
        craft_tradition_id=uuid.uuid4(),
        artisan_id=artisan_2,
        session_id=shared_session,  # Overlap on session!
    )

    ds1 = BenchmarkDataset(dataset_id="d1", version="1", name="1", description="", samples=[s1])
    ds2 = BenchmarkDataset(dataset_id="d2", version="1", name="2", description="", samples=[s2])

    with pytest.raises(DataLeakageError, match="recording session"):
        validate_anti_leakage_split(ds1, ds2)


def test_gold_evidence_reference_temporal_validation() -> None:
    """Verify GoldEvidenceReference validates start/end time ordering and positive confidence."""
    master_media_id = uuid.uuid4()
    evidence_id = uuid.uuid4()

    # Valid interval
    ref = GoldEvidenceReference(
        evidence_id=evidence_id,
        master_media_id=master_media_id,
        modality="video",
        start_time_seconds=10.0,
        end_time_seconds=20.0,
        confidence=0.9,
    )
    assert ref.start_time_seconds == 10.0
    assert ref.end_time_seconds == 20.0

    # Inverted interval (end < start)
    with pytest.raises(ValueError, match="end_time_seconds"):
        GoldEvidenceReference(
            evidence_id=evidence_id,
            master_media_id=master_media_id,
            modality="video",
            start_time_seconds=25.0,
            end_time_seconds=10.0,
        )

    # Zero or negative confidence
    with pytest.raises(ValueError):
        GoldEvidenceReference(
            evidence_id=evidence_id,
            master_media_id=master_media_id,
            modality="video",
            confidence=0.0,
        )


def test_gold_proposition_validation() -> None:
    """Verify GoldProposition requires evidence anchors for ENTAILED and forbids them for UNSUPPORTED."""
    anchor_id = uuid.uuid4()

    # ENTAILED without supporting anchor
    with pytest.raises(ValueError, match="must reference at least one supporting evidence anchor"):
        GoldProposition(
            proposition_id="p1",
            text="Factual craft proposition",
            expected_label="ENTAILED",
            supporting_anchor_ids=[],
        )

    # UNSUPPORTED with supporting anchor
    with pytest.raises(ValueError, match="must not specify supporting evidence anchors"):
        GoldProposition(
            proposition_id="p2",
            text="Fabricated craft proposition",
            expected_label="UNSUPPORTED",
            supporting_anchor_ids=[anchor_id],
        )

    # Empty text
    with pytest.raises(ValueError, match="must not be empty"):
        GoldProposition(
            proposition_id="p3",
            text="   ",
            expected_label="ENTAILED",
            supporting_anchor_ids=[anchor_id],
        )


def test_benchmark_sample_integrity_validations() -> None:
    """Verify BenchmarkSample validates abstention consistency, claim disjointness, and anchor references."""
    artisan_id = uuid.uuid4()
    session_id = uuid.uuid4()
    claim_id = uuid.uuid4()
    evidence_id = uuid.uuid4()

    # 1. Claim overlap between positive and negative
    with pytest.raises(ValueError, match="Claim IDs cannot be both positive and negative"):
        BenchmarkSample(
            query_id=uuid.uuid4(),
            query_text="Sample query",
            craft_tradition_id=uuid.uuid4(),
            artisan_id=artisan_id,
            session_id=session_id,
            positive_claim_ids=[claim_id],
            negative_claim_ids=[claim_id],
        )

    # 2. Abstention with positive claims
    with pytest.raises(ValueError, match="must not specify positive_claim_ids"):
        BenchmarkSample(
            query_id=uuid.uuid4(),
            query_text="Unanswerable query",
            craft_tradition_id=uuid.uuid4(),
            artisan_id=artisan_id,
            session_id=session_id,
            positive_claim_ids=[claim_id],
            expected_abstention=True,
            abstention_category="OUT_OF_DOMAIN",
        )

    # 3. Abstention without category
    with pytest.raises(ValueError, match="must specify a valid abstention_category"):
        BenchmarkSample(
            query_id=uuid.uuid4(),
            query_text="Unanswerable query",
            craft_tradition_id=uuid.uuid4(),
            artisan_id=artisan_id,
            session_id=session_id,
            expected_abstention=True,
            abstention_category=None,
        )

    # 4. Non-abstention with abstention category specified
    with pytest.raises(ValueError, match="must not specify an abstention_category"):
        BenchmarkSample(
            query_id=uuid.uuid4(),
            query_text="Answerable query",
            craft_tradition_id=uuid.uuid4(),
            artisan_id=artisan_id,
            session_id=session_id,
            expected_abstention=False,
            abstention_category="OUT_OF_DOMAIN",
        )

    # 5. Proposition citing unknown evidence anchor
    with pytest.raises(ValueError, match="references unknown evidence anchors"):
        BenchmarkSample(
            query_id=uuid.uuid4(),
            query_text="Craft query",
            craft_tradition_id=uuid.uuid4(),
            artisan_id=artisan_id,
            session_id=session_id,
            evidence_references=[
                GoldEvidenceReference(
                    evidence_id=evidence_id,
                    master_media_id=uuid.uuid4(),
                    modality="transcript",
                )
            ],
            propositions=[
                GoldProposition(
                    proposition_id="p1",
                    text="Proposition citing unknown anchor",
                    expected_label="ENTAILED",
                    supporting_anchor_ids=[uuid.uuid4()],  # Unknown anchor!
                )
            ],
        )


def test_authoritative_consent_verification_with_consent_deeds() -> None:
    """Verify verify_dataset_consent_compliance checks authoritative ConsentDeed records and fails closed."""
    from evaluation.benchmarks.loader import (
        ConsentViolationError,
        verify_dataset_consent_compliance,
    )

    from app.domain.consent import ConsentDeed

    artisan_id = uuid.uuid4()
    media_id = uuid.uuid4()
    evidence_id = uuid.uuid4()

    sample = BenchmarkSample(
        query_id=uuid.uuid4(),
        query_text="Sample consented query",
        craft_tradition_id=uuid.uuid4(),
        artisan_id=artisan_id,
        session_id=uuid.uuid4(),
        evidence_references=[
            GoldEvidenceReference(
                evidence_id=evidence_id,
                master_media_id=media_id,
                modality="video",
            )
        ],
    )
    dataset = BenchmarkDataset(
        dataset_id="test_consent_ds",
        version="1.0.0",
        name="Consent Test Dataset",
        description="",
        samples=[sample],
    )

    # Valid authoritative deeds for both artisan and media asset
    artisan_deed = ConsentDeed(
        artisan_id=artisan_id,
        allows_evaluation_use=True,
        is_revoked=False,
    )
    media_deed = ConsentDeed(
        artisan_id=artisan_id,
        media_asset_id=media_id,
        allows_evaluation_use=True,
        is_revoked=False,
    )

    # 1. Passes with valid active deeds
    verify_dataset_consent_compliance(dataset, [artisan_deed, media_deed])

    # 2. Fails closed if media deed is missing
    with pytest.raises(ConsentViolationError, match="Media asset"):
        verify_dataset_consent_compliance(dataset, [artisan_deed])

    # 3. Fails closed if artisan deed is revoked
    revoked_artisan_deed = artisan_deed.revoke()
    with pytest.raises(ConsentViolationError, match="Artisan"):
        verify_dataset_consent_compliance(dataset, [revoked_artisan_deed, media_deed])

    # 4. Fails closed if deed has allows_evaluation_use=False
    unauthorized_deed = ConsentDeed(
        artisan_id=artisan_id,
        allows_evaluation_use=False,
        is_revoked=False,
    )
    with pytest.raises(ConsentViolationError, match="Artisan"):
        verify_dataset_consent_compliance(dataset, [unauthorized_deed, media_deed])
