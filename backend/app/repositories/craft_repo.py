"""Craft Repository for Traditions, Artisans, Tools, Materials, and Usages.

Translates between SQLAlchemy ORM persistence models and pure domain entities.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.craft import (
    ArtisanProfile as ArtisanProfileORM,
)
from app.db.models.craft import (
    CraftTradition as CraftTraditionORM,
)
from app.db.models.craft import (
    Material as MaterialORM,
)
from app.db.models.craft import (
    MaterialUsage as MaterialUsageORM,
)
from app.db.models.craft import (
    Tool as ToolORM,
)
from app.db.models.craft import (
    ToolUsage as ToolUsageORM,
)
from app.domain.base import generate_uuid7
from app.domain.craft import (
    CANONICAL_CRAFT_TRADITIONS,
    ArtisanProfile,
    CraftTradition,
    Material,
    MaterialUsage,
    Tool,
    ToolUsage,
)


def _to_domain_tradition(orm: CraftTraditionORM) -> CraftTradition:
    return CraftTradition(
        id=orm.id,
        name=orm.name,
        code=orm.code,
        origin_region=orm.origin_region,
        description=orm.description,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _to_domain_artisan(orm: ArtisanProfileORM) -> ArtisanProfile:
    return ArtisanProfile(
        id=orm.id,
        tradition_id=orm.tradition_id,
        user_id=orm.user_id,
        full_name=orm.full_name,
        vernacular_name=orm.vernacular_name,
        workshop_name=orm.workshop_name,
        geographic_cluster=orm.geographic_cluster,
        years_of_experience=orm.years_of_experience,
        biography=orm.biography,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _to_domain_tool(orm: ToolORM) -> Tool:
    return Tool(
        id=orm.id,
        tradition_id=orm.tradition_id,
        name_original=orm.name_original,
        name_normalized_en=orm.name_normalized_en,
        description=orm.description,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _to_domain_tool_usage(orm: ToolUsageORM) -> ToolUsage:
    return ToolUsage(
        id=orm.id,
        tool_id=orm.tool_id,
        material_id=orm.material_id,
        context_description=orm.context_description,
        technique_or_handling=orm.technique_or_handling,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _to_domain_material(orm: MaterialORM) -> Material:
    return Material(
        id=orm.id,
        tradition_id=orm.tradition_id,
        name_original=orm.name_original,
        name_normalized_en=orm.name_normalized_en,
        material_type=orm.material_type,
        description=orm.description,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _to_domain_material_usage(orm: MaterialUsageORM) -> MaterialUsage:
    return MaterialUsage(
        id=orm.id,
        material_id=orm.material_id,
        tool_id=orm.tool_id,
        context_description=orm.context_description,
        proportions_or_preparation=orm.proportions_or_preparation,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


class CraftRepository:
    """Async repository for Traditions, Artisans, Tools, Materials, and Contextual Usages."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_tradition(
        self,
        name: str,
        code: str,
        origin_region: str | None = None,
        description: str | None = None,
        tradition_id: uuid.UUID | None = None,
    ) -> CraftTradition:
        """Create a new craft tradition."""
        domain_entity = CraftTradition(
            id=tradition_id or generate_uuid7(),
            name=name,
            code=code,
            origin_region=origin_region,
            description=description,
        )
        orm = CraftTraditionORM(
            id=domain_entity.id,
            name=name,
            code=code,
            origin_region=origin_region,
            description=description,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_tradition(orm)

    async def get_tradition(self, tradition_id: uuid.UUID) -> CraftTradition | None:
        """Fetch craft tradition by ID."""
        stmt = select(CraftTraditionORM).where(CraftTraditionORM.id == tradition_id)
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_tradition(orm) if orm else None

    async def get_tradition_by_code(self, code: str) -> CraftTradition | None:
        """Fetch craft tradition by unique code."""
        stmt = select(CraftTraditionORM).where(CraftTraditionORM.code == code)
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_tradition(orm) if orm else None

    async def list_traditions(self) -> list[CraftTradition]:
        """List all registered craft traditions."""
        stmt = select(CraftTraditionORM).order_by(CraftTraditionORM.name.asc())
        result = await self._session.execute(stmt)
        return [_to_domain_tradition(row) for row in result.scalars().all()]

    async def seed_canonical_traditions(self) -> list[CraftTradition]:
        """Ensure canonical craft traditions exist in the database without creating duplicate entries."""
        seeded: list[CraftTradition] = []
        for t in CANONICAL_CRAFT_TRADITIONS:
            existing = await self.get_tradition(t["id"])
            if existing is None:
                existing = await self.get_tradition_by_code(t["code"])
            if existing is None:
                created = await self.create_tradition(
                    name=t["name"],
                    code=t["code"],
                    origin_region=t.get("origin_region"),
                    description=t.get("description"),
                    tradition_id=t["id"],
                )
                seeded.append(created)
            else:
                seeded.append(existing)
        return seeded

    async def create_artisan(
        self,
        tradition_id: uuid.UUID,
        full_name: str,
        user_id: uuid.UUID | None = None,
        vernacular_name: str | None = None,
        workshop_name: str | None = None,
        geographic_cluster: str | None = None,
        years_of_experience: int | None = None,
        biography: str | None = None,
        artisan_id: uuid.UUID | None = None,
    ) -> ArtisanProfile:
        """Create a new artisan profile."""
        domain_entity = ArtisanProfile(
            id=artisan_id or generate_uuid7(),
            tradition_id=tradition_id,
            user_id=user_id,
            full_name=full_name,
            vernacular_name=vernacular_name,
            workshop_name=workshop_name,
            geographic_cluster=geographic_cluster,
            years_of_experience=years_of_experience,
            biography=biography,
        )
        orm = ArtisanProfileORM(
            id=domain_entity.id,
            tradition_id=tradition_id,
            user_id=user_id,
            full_name=full_name,
            vernacular_name=vernacular_name,
            workshop_name=workshop_name,
            geographic_cluster=geographic_cluster,
            years_of_experience=years_of_experience,
            biography=biography,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_artisan(orm)

    async def get_artisan(self, artisan_id: uuid.UUID) -> ArtisanProfile | None:
        """Fetch artisan profile by ID."""
        stmt = select(ArtisanProfileORM).where(ArtisanProfileORM.id == artisan_id)
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_artisan(orm) if orm else None

    async def get_artisan_by_user_id(self, user_id: uuid.UUID) -> ArtisanProfile | None:
        """Fetch artisan profile bound to an authenticated user account."""
        stmt = select(ArtisanProfileORM).where(ArtisanProfileORM.user_id == user_id)
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_artisan(orm) if orm else None

    async def list_artisans_by_tradition(self, tradition_id: uuid.UUID) -> list[ArtisanProfile]:
        """List all artisans practicing a given craft tradition."""
        stmt = (
            select(ArtisanProfileORM)
            .where(ArtisanProfileORM.tradition_id == tradition_id)
            .order_by(ArtisanProfileORM.full_name.asc())
        )
        result = await self._session.execute(stmt)
        return [_to_domain_artisan(row) for row in result.scalars().all()]

    async def create_tool(
        self,
        tradition_id: uuid.UUID,
        name_original: str,
        name_normalized_en: str,
        description: str | None = None,
        tool_id: uuid.UUID | None = None,
    ) -> Tool:
        """Register a reusable craft tool."""
        domain_entity = Tool(
            id=tool_id or generate_uuid7(),
            tradition_id=tradition_id,
            name_original=name_original,
            name_normalized_en=name_normalized_en,
            description=description,
        )
        orm = ToolORM(
            id=domain_entity.id,
            tradition_id=tradition_id,
            name_original=name_original,
            name_normalized_en=name_normalized_en,
            description=description,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_tool(orm)

    async def get_tool(self, tool_id: uuid.UUID) -> Tool | None:
        """Fetch tool by ID."""
        stmt = select(ToolORM).where(ToolORM.id == tool_id)
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_tool(orm) if orm else None

    async def list_tools_by_tradition(self, tradition_id: uuid.UUID) -> list[Tool]:
        """List all tools associated with a craft tradition."""
        stmt = (
            select(ToolORM)
            .where(ToolORM.tradition_id == tradition_id)
            .order_by(ToolORM.name_original.asc())
        )
        result = await self._session.execute(stmt)
        return [_to_domain_tool(row) for row in result.scalars().all()]

    async def create_tool_usage(
        self,
        tool_id: uuid.UUID,
        context_description: str,
        material_id: uuid.UUID | None = None,
        technique_or_handling: str | None = None,
        usage_id: uuid.UUID | None = None,
    ) -> ToolUsage:
        """Record contextual usage or handling technique of a tool."""
        domain_entity = ToolUsage(
            id=usage_id or generate_uuid7(),
            tool_id=tool_id,
            material_id=material_id,
            context_description=context_description,
            technique_or_handling=technique_or_handling,
        )
        orm = ToolUsageORM(
            id=domain_entity.id,
            tool_id=tool_id,
            material_id=material_id,
            context_description=context_description,
            technique_or_handling=technique_or_handling,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_tool_usage(orm)

    async def get_tool_usage(self, usage_id: uuid.UUID) -> ToolUsage | None:
        """Fetch tool usage by ID."""
        stmt = select(ToolUsageORM).where(ToolUsageORM.id == usage_id)
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_tool_usage(orm) if orm else None

    async def list_tool_usages(self, tool_id: uuid.UUID) -> list[ToolUsage]:
        """List all contextual usages of a tool."""
        stmt = (
            select(ToolUsageORM)
            .where(ToolUsageORM.tool_id == tool_id)
            .order_by(ToolUsageORM.created_at.desc())
        )
        result = await self._session.execute(stmt)
        return [_to_domain_tool_usage(row) for row in result.scalars().all()]

    async def create_material(
        self,
        tradition_id: uuid.UUID,
        name_original: str,
        name_normalized_en: str,
        material_type: str | None = None,
        description: str | None = None,
        material_id: uuid.UUID | None = None,
    ) -> Material:
        """Register a reusable craft material."""
        domain_entity = Material(
            id=material_id or generate_uuid7(),
            tradition_id=tradition_id,
            name_original=name_original,
            name_normalized_en=name_normalized_en,
            material_type=material_type,
            description=description,
        )
        orm = MaterialORM(
            id=domain_entity.id,
            tradition_id=tradition_id,
            name_original=name_original,
            name_normalized_en=name_normalized_en,
            material_type=material_type,
            description=description,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_material(orm)

    async def get_material(self, material_id: uuid.UUID) -> Material | None:
        """Fetch material by ID."""
        stmt = select(MaterialORM).where(MaterialORM.id == material_id)
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_material(orm) if orm else None

    async def list_materials_by_tradition(self, tradition_id: uuid.UUID) -> list[Material]:
        """List all materials associated with a craft tradition."""
        stmt = (
            select(MaterialORM)
            .where(MaterialORM.tradition_id == tradition_id)
            .order_by(MaterialORM.name_original.asc())
        )
        result = await self._session.execute(stmt)
        return [_to_domain_material(row) for row in result.scalars().all()]

    async def create_material_usage(
        self,
        material_id: uuid.UUID,
        context_description: str,
        tool_id: uuid.UUID | None = None,
        proportions_or_preparation: str | None = None,
        usage_id: uuid.UUID | None = None,
    ) -> MaterialUsage:
        """Record contextual formulation or preparation of a material."""
        domain_entity = MaterialUsage(
            id=usage_id or generate_uuid7(),
            material_id=material_id,
            tool_id=tool_id,
            context_description=context_description,
            proportions_or_preparation=proportions_or_preparation,
        )
        orm = MaterialUsageORM(
            id=domain_entity.id,
            material_id=material_id,
            tool_id=tool_id,
            context_description=context_description,
            proportions_or_preparation=proportions_or_preparation,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_material_usage(orm)

    async def get_material_usage(self, usage_id: uuid.UUID) -> MaterialUsage | None:
        """Fetch material usage by ID."""
        stmt = select(MaterialUsageORM).where(MaterialUsageORM.id == usage_id)
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_material_usage(orm) if orm else None

    async def list_material_usages(self, material_id: uuid.UUID) -> list[MaterialUsage]:
        """List all contextual usages of a material."""
        stmt = (
            select(MaterialUsageORM)
            .where(MaterialUsageORM.material_id == material_id)
            .order_by(MaterialUsageORM.created_at.desc())
        )
        result = await self._session.execute(stmt)
        return [_to_domain_material_usage(row) for row in result.scalars().all()]
