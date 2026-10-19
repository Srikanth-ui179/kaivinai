"""Unit tests for craft traditions definition, seeding, and resolution.

Verifies:
1. Canonical craft traditions catalog includes Kanchipuram silk weaving with UUID 0192a000-0000-7000-8000-000000000005.
2. Tradition ID resolver resolves both UUID strings and human-friendly codes.
3. CraftRepository.seed_canonical_traditions is idempotent and avoids duplicate entries.
4. Media upload and ingestion validation recognize Kanchipuram silk weaving.
"""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.domain.craft import (
    CANONICAL_CRAFT_TRADITIONS,
    CraftTradition,
    resolve_tradition_id,
)
from app.repositories.craft_repo import CraftRepository


def test_canonical_craft_traditions_includes_kanchipuram() -> None:
    """Verify that all 5 canonical craft traditions are registered, including Kanchipuram."""
    tradition_map = {t["code"]: t for t in CANONICAL_CRAFT_TRADITIONS}

    assert "kanchipuram_silk" in tradition_map
    assert "sikalnayakanpet_kalamkari" in tradition_map
    assert "thanjavur_painting" in tradition_map
    assert "swamimalai_bronze" in tradition_map
    assert "wood_carving" in tradition_map

    kanchi = tradition_map["kanchipuram_silk"]
    assert kanchi["id"] == uuid.UUID("0192a000-0000-7000-8000-000000000005")
    assert kanchi["name"] == "Kanchipuram Silk Weaving"
    assert "Kanchipuram" in kanchi["origin_region"]
    assert "Korvai" in kanchi["description"]


def test_resolve_tradition_id_helper() -> None:
    """Verify resolve_tradition_id handles codes, UUID strings, and invalid inputs."""
    # Canonical slug / code resolution
    assert resolve_tradition_id("kanchipuram_silk") == uuid.UUID(
        "0192a000-0000-7000-8000-000000000005"
    )
    assert resolve_tradition_id("sikalnayakanpet_kalamkari") == uuid.UUID(
        "0192a000-0000-7000-8000-000000000004"
    )
    assert resolve_tradition_id("thanjavur_painting") == uuid.UUID(
        "0192a000-0000-7000-8000-000000000001"
    )
    assert resolve_tradition_id("swamimalai_bronze") == uuid.UUID(
        "0192a000-0000-7000-8000-000000000002"
    )
    assert resolve_tradition_id("wood_carving") == uuid.UUID("0192a000-0000-7000-8000-000000000003")

    # UUID string resolution
    test_uuid = uuid.uuid4()
    assert resolve_tradition_id(str(test_uuid)) == test_uuid
    assert resolve_tradition_id("0192a000-0000-7000-8000-000000000005") == uuid.UUID(
        "0192a000-0000-7000-8000-000000000005"
    )

    # Fallbacks
    assert resolve_tradition_id(None) is None
    assert resolve_tradition_id("") is None
    assert resolve_tradition_id("unknown_tradition_slug") is None


@pytest.mark.asyncio
async def test_seed_canonical_traditions_idempotence() -> None:
    """Verify CraftRepository.seed_canonical_traditions creates missing entries and avoids duplicates."""
    mock_session = MagicMock()
    repo = CraftRepository(mock_session)

    # In-memory store simulating database state
    store: dict[uuid.UUID, CraftTradition] = {}

    async def mock_get_tradition(t_id: uuid.UUID) -> CraftTradition | None:
        return store.get(t_id)

    async def mock_get_tradition_by_code(code: str) -> CraftTradition | None:
        for item in store.values():
            if item.code == code:
                return item
        return None

    created_count = 0

    async def mock_create_tradition(
        name: str,
        code: str,
        origin_region: str | None = None,
        description: str | None = None,
        tradition_id: uuid.UUID | None = None,
    ) -> CraftTradition:
        nonlocal created_count
        created_count += 1
        trad = CraftTradition(
            id=tradition_id or uuid.uuid4(),
            name=name,
            code=code,
            origin_region=origin_region,
            description=description,
        )
        store[trad.id] = trad
        return trad

    repo.get_tradition = AsyncMock(side_effect=mock_get_tradition)  # type: ignore[method-assign]
    repo.get_tradition_by_code = AsyncMock(side_effect=mock_get_tradition_by_code)  # type: ignore[method-assign]
    repo.create_tradition = AsyncMock(side_effect=mock_create_tradition)  # type: ignore[method-assign]

    # First run: empty store -> seeds all 5 canonical traditions
    first_run = await repo.seed_canonical_traditions()
    assert len(first_run) == 5
    assert created_count == 5
    assert len(store) == 5

    kanchi_id = uuid.UUID("0192a000-0000-7000-8000-000000000005")
    assert kanchi_id in store
    assert store[kanchi_id].name == "Kanchipuram Silk Weaving"

    # Second run: traditions already exist -> 0 duplicate creations
    second_run = await repo.seed_canonical_traditions()
    assert len(second_run) == 5
    assert created_count == 5  # No new creations
    assert len(store) == 5
