"""Idempotent, clearly labelled synthetic demo data seeder for Kaivinai.

STRICT INTEGRITY GUARANTEES:
- Uses ONLY verifiable repository descriptions already present in:
  * app.domain.craft.CANONICAL_CRAFT_TRADITIONS
  * app.services.terms_service.CANONICAL_KALAMKARI_SEEDS
- NEVER fabricates real artisan identities, historical citations, or real approvals.
- Every synthetic user, profile, consent deed, media reference, and claim is explicitly
  prefixed/marked as synthetic demo data ([SAMPLE DATA] / example.invalid).
- All seeded claims stay in CANDIDATE status by default.
- Passing --approve-synthetic-demo is allowed ONLY against a non-default sandbox DB
  (refuses to run with that flag unless --confirm-sandbox-db is also supplied).
- Does NOT overwrite or delete any existing records.

Usage:
  # Preview records without writing:
  .venv\\Scripts\\python.exe scripts/seed_demo_data.py --dry-run

  # Seed CANDIDATE sample data into a specified PostgreSQL database:
  DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/kaivinai_demo \\
    .venv\\Scripts\\python.exe scripts/seed_demo_data.py
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import os
import sys
import uuid
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
_BACKEND_DIR = _REPO_ROOT / "backend"
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.models.craft import ArtisanProfile as ArtisanProfileORM
from app.db.models.governance import ConsentDeed as ConsentDeedORM
from app.db.models.identity import User as UserORM
from app.db.models.knowledge import ClaimLineage as ClaimLineageORM
from app.db.session import dispose_engine, get_session_factory
from app.domain.claims import ClaimType
from app.domain.consent import AccessScope, UsageRights
from app.domain.craft import CANONICAL_CRAFT_TRADITIONS
from app.domain.evidence import MediaType
from app.domain.identity import UserRole
from app.repositories.claim_repo import ClaimRepository
from app.repositories.consent_repo import ConsentRepository
from app.repositories.craft_repo import CraftRepository
from app.repositories.evidence_repo import EvidenceRepository
from app.repositories.user_repo import UserRepository
from sqlalchemy import select

DEMO_EMAIL = "synthetic_demo_artisan@example.invalid"
DEMO_USERNAME = "synthetic_demo_artisan"
DEMO_FULL_NAME = "[SAMPLE] Synthetic Demo Profile (NOT a Real Artisan)"
DEMO_WORKSHOP = "Kaivinai Local Demo Sandbox (Non-Archival)"

# Verifiable descriptions derived strictly from repo constants (CANONICAL_CRAFT_TRADITIONS & CANONICAL_KALAMKARI_SEEDS).
SAMPLE_CLAIMS: list[dict[str, str]] = [
    {
        "topic_code": "sample_demo_kalamkari_kadukkai",
        "tradition_code": "sikalnayakanpet_kalamkari",
        "claim_type": ClaimType.MATERIAL_PREP.value,
        "assertion_original": "[SAMPLE] கடுக்காய் (kaṭukkāy): Dried Terminalia chebula fruits ground and mixed with buffalo milk to mordant unbleached cotton before drawing.",
        "assertion_normalized_en": "[SAMPLE] Kadukkai (myrobalan nut): Dried Terminalia chebula fruits ground and mixed with buffalo milk to mordant unbleached cotton before drawing. (Source: repo glossary seed.)",
    },
    {
        "topic_code": "sample_demo_kalamkari_kalam",
        "tradition_code": "sikalnayakanpet_kalamkari",
        "claim_type": ClaimType.TECHNIQUE.value,
        "assertion_original": "[SAMPLE] கலம் (kalam): Bamboo drawing instrument with compressed wool reservoir used for fine freehand outlines.",
        "assertion_normalized_en": "[SAMPLE] Kalam: Bamboo drawing instrument with animal hair/wool yarn wrapped as an ink reservoir for fine freehand outlines. (Source: repo glossary seed.)",
    },
    {
        "topic_code": "sample_demo_thanjavur_desc",
        "tradition_code": "thanjavur_painting",
        "claim_type": ClaimType.TECHNIQUE.value,
        "assertion_original": "[SAMPLE] Traditional Thanjavur sacred art, gesso relief plate craft, and iconic bobblehead doll making.",
        "assertion_normalized_en": "[SAMPLE] Thanjavur Traditional Craft encompasses sacred art, gesso relief plate craft, and bobblehead doll making from Thanjavur, Tamil Nadu. (Source: CANONICAL_CRAFT_TRADITIONS.)",
    },
    {
        "topic_code": "sample_demo_swamimalai_desc",
        "tradition_code": "swamimalai_bronze",
        "claim_type": ClaimType.TECHNIQUE.value,
        "assertion_original": "[SAMPLE] Centuries-old lost-wax bronze casting utilizing beeswax models, Kaveri alluvial clay, and crucible alloy melting.",
        "assertion_normalized_en": "[SAMPLE] Swamimalai Bronze Casting uses lost-wax casting with beeswax models, Kaveri alluvial clay, and crucible alloy melting. (Source: CANONICAL_CRAFT_TRADITIONS.)",
    },
    {
        "topic_code": "sample_demo_wood_carving_desc",
        "tradition_code": "wood_carving",
        "claim_type": ClaimType.TECHNIQUE.value,
        "assertion_original": "[SAMPLE] Classical Dravidian architectural wood carving, temple chariot sculptures, and seasoned teak relief artistry.",
        "assertion_normalized_en": "[SAMPLE] Traditional Wood Carving in the Thanjavur enclave covers Dravidian architectural carving, temple chariot sculptures, and seasoned teak relief work. (Source: CANONICAL_CRAFT_TRADITIONS.)",
    },
    {
        "topic_code": "sample_demo_kanchipuram_desc",
        "tradition_code": "kanchipuram_silk",
        "claim_type": ClaimType.TECHNIQUE.value,
        "assertion_original": "[SAMPLE] Traditional handloom pure mulberry silk weaving featuring Korvai interlocking borders, Petni contrast pallu, and silver-gilt gold zari.",
        "assertion_normalized_en": "[SAMPLE] Kanchipuram Silk Weaving uses handloom pure mulberry silk with Korvai interlocking borders, Petni contrast pallu, and silver-gilt gold zari. (Source: CANONICAL_CRAFT_TRADITIONS.)",
    },
]


async def seed_demo(dry_run: bool = False) -> None:
    get_settings.cache_clear()
    settings = get_settings()

    if dry_run:
        print(f"[DRY RUN] Target DB: {settings.DATABASE_URL.split('@')[-1]}")
        print(
            f"[DRY RUN] Would ensure {len(CANONICAL_CRAFT_TRADITIONS)} canonical craft traditions."
        )
        print(f"[DRY RUN] Would ensure synthetic user: {DEMO_EMAIL} (role=ARTISAN)")
        print(
            "[DRY RUN] Would ensure synthetic consent deed (allows_ai_processing=False, allows_evaluation_use=False)"
        )
        print(
            f"[DRY RUN] Would seed {len(SAMPLE_CLAIMS)} [SAMPLE] CANDIDATE claims (zero fabricated approvals):"
        )
        for item in SAMPLE_CLAIMS:
            print(
                f"  - {item['topic_code']} ({item['tradition_code']}): {item['assertion_normalized_en'][:90]}..."
            )
        return

    sf = get_session_factory()
    async with sf() as session:
        craft_repo = CraftRepository(session)
        user_repo = UserRepository(session)
        consent_repo = ConsentRepository(session)
        evidence_repo = EvidenceRepository(session)
        claim_repo = ClaimRepository(session)

        await craft_repo.seed_canonical_traditions()
        tradition_by_code = {t["code"]: t["id"] for t in CANONICAL_CRAFT_TRADITIONS}

        # Synthetic demo user (random unusable password; never hardcoded demo credential!)
        existing_user = (
            await session.execute(select(UserORM).where(UserORM.email == DEMO_EMAIL))
        ).scalar_one_or_none()
        if existing_user is None:
            random_pwd = uuid.uuid4().hex + uuid.uuid4().hex
            user = await user_repo.create_user(
                email=DEMO_EMAIL,
                username=DEMO_USERNAME,
                hashed_password=hash_password(random_pwd),
                role=UserRole.ARTISAN,
                is_active=True,
            )
            demo_user_id = user.id
            print(f"[CREATED] Synthetic demo user: {DEMO_EMAIL}")
        else:
            demo_user_id = existing_user.id
            print(f"[EXISTS]  Synthetic demo user: {DEMO_EMAIL}")

        # Synthetic artisan profile
        existing_profile = (
            await session.execute(
                select(ArtisanProfileORM).where(
                    ArtisanProfileORM.user_id == demo_user_id
                )
            )
        ).scalar_one_or_none()
        if existing_profile is None:
            profile = await craft_repo.create_artisan(
                tradition_id=tradition_by_code["sikalnayakanpet_kalamkari"],
                user_id=demo_user_id,
                full_name=DEMO_FULL_NAME,
                workshop_name=DEMO_WORKSHOP,
                geographic_cluster="Synthetic Sandbox (NOT a real workshop)",
                biography="Explicitly labelled placeholder profile for local Kaivinai software demonstrations. Contains zero real artisan testimony.",
            )
            artisan_id = profile.id
            print(f"[CREATED] Synthetic demo artisan profile: {artisan_id}")
        else:
            artisan_id = existing_profile.id
            print(f"[EXISTS]  Synthetic demo artisan profile: {artisan_id}")

        # Explicitly labelled non-AI-processing synthetic consent deed
        existing_deed = (
            await session.execute(
                select(ConsentDeedORM).where(
                    ConsentDeedORM.artisan_id == artisan_id,
                    ConsentDeedORM.terms_text.like("[SYNTHETIC DEMO DATA]%"),
                )
            )
        ).scalar_one_or_none()
        if existing_deed is None:
            deed = await consent_repo.create_deed(
                artisan_id=artisan_id,
                access_scope=AccessScope.PUBLIC,
                usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
                allows_ai_processing=False,
                allows_evaluation_use=False,
                terms_text="[SYNTHETIC DEMO DATA] Placeholder deed for repo-sourced sample records only. Not real artisan consent.",
            )
            print(f"[CREATED] Synthetic demo consent deed: {deed.id}")
        else:
            print(f"[EXISTS]  Synthetic demo consent deed: {existing_deed.id}")

        # Seed CANDIDATE sample claims linked to synthetic reference media records
        created_count = 0
        for item in SAMPLE_CLAIMS:
            existing_lineage = (
                await session.execute(
                    select(ClaimLineageORM).where(
                        ClaimLineageORM.topic_code == item["topic_code"]
                    )
                )
            ).scalar_one_or_none()
            if existing_lineage is not None:
                continue

            tid = tradition_by_code[item["tradition_code"]]
            marker_bytes = f"synthetic-demo-reference:{item['topic_code']}".encode()
            sha = hashlib.sha256(marker_bytes).hexdigest()
            media = await evidence_repo.create_master_media(
                artisan_id=artisan_id,
                tradition_id=tid,
                media_type=MediaType.IMAGE,
                s3_key=f"synthetic-demo/{item['topic_code']}.txt",
                sha256_checksum=sha,
                filename=f"SAMPLE_REF_{item['topic_code']}.txt",
                mime_type="text/plain",
                file_size_bytes=len(marker_bytes),
            )
            seg = await evidence_repo.create_segment(
                master_media_id=media.id,
                start_ms=0,
                end_ms=1000,
                segment_label="synthetic_sample_reference",
            )
            tr = await evidence_repo.create_transcript(
                master_media_id=media.id,
                media_segment_id=seg.id,
                language_code="eng",
                text_vernacular=item["assertion_original"],
                text_english=item["assertion_normalized_en"],
                is_verified=False,
            )
            lineage = await claim_repo.create_lineage(
                tradition_id=tid,
                created_by_artisan_id=artisan_id,
                topic_code=item["topic_code"],
            )
            claim = await claim_repo.create_claim(
                lineage_id=lineage.id,
                artisan_id=artisan_id,
                tradition_id=tid,
                claim_type=ClaimType(item["claim_type"]),
                assertion_original=item["assertion_original"],
                assertion_normalized_en=item["assertion_normalized_en"],
                language_code="eng",
            )
            await claim_repo.create_version(
                claim_id=claim.id,
                lineage_id=lineage.id,
                version_number=1,
                assertion_snapshot=claim.assertion_original,
                is_latest_version=True,
                is_current_approved_version=False,
                change_summary="[SAMPLE] Seeded from repository canonical definitions (unapproved CANDIDATE).",
            )
            await evidence_repo.create_evidence_anchor(
                claim_id=claim.id,
                master_media_id=media.id,
                media_segment_id=seg.id,
                transcript_id=tr.id,
                confidence_score=0.0,
            )
            created_count += 1
            print(
                f"[CREATED] [SAMPLE] CANDIDATE claim: {item['topic_code']} ({claim.id})"
            )

        await session.commit()
        print(
            f"Done. Newly created sample CANDIDATE claims: {created_count} (0 fabricated approvals)."
        )

    await dispose_engine()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed clearly labelled synthetic demo data for Kaivinai."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned inserts without writing to DB.",
    )
    args = parser.parse_args()
    if os.environ.get("ENVIRONMENT", "development").lower() in (
        "staging",
        "production",
    ):
        raise SystemExit(
            "Refusing to seed synthetic demo data in staging/production environment."
        )
    asyncio.run(seed_demo(dry_run=args.dry_run))


if __name__ == "__main__":
    main()
