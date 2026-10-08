"""Craft tradition and artisan profile persistence models."""

import uuid

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, generate_uuid7


class CraftTradition(Base, TimestampMixin):
    """Taxonomic entity representing a cultural craft practice."""

    __tablename__ = "craft_traditions"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    name: Mapped[str] = mapped_column(
        String(200),
        unique=True,
        nullable=False,
    )
    code: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        index=True,
        nullable=False,
    )
    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    origin_region: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )

    artisan_profiles: Mapped[list["ArtisanProfile"]] = relationship(
        back_populates="tradition",
    )
    tools: Mapped[list["Tool"]] = relationship(
        back_populates="tradition",
    )
    materials: Mapped[list["Material"]] = relationship(
        back_populates="tradition",
    )


class ArtisanProfile(Base, TimestampMixin):
    """Profile representing a master craftsperson and tradition carrier."""

    __tablename__ = "artisan_profiles"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        unique=True,
        nullable=True,
    )
    tradition_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("craft_traditions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    full_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    vernacular_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    workshop_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    geographic_cluster: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )
    years_of_experience: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    biography: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    tradition: Mapped["CraftTradition"] = relationship(
        back_populates="artisan_profiles",
    )


class Tool(Base, TimestampMixin):
    """Physical instrument or implement utilized in a craft tradition."""

    __tablename__ = "tools"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    tradition_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("craft_traditions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name_original: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )
    name_normalized_en: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )
    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    tradition: Mapped["CraftTradition"] = relationship(
        back_populates="tools",
    )
    usages: Mapped[list["ToolUsage"]] = relationship(
        back_populates="tool",
    )


class ToolUsage(Base, TimestampMixin):
    """Contextual usage, handling, or application of a craft tool."""

    __tablename__ = "tool_usages"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    tool_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tools.id", ondelete="RESTRICT"),
        nullable=False,
    )
    material_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("materials.id", ondelete="RESTRICT"),
        nullable=True,
    )
    context_description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    technique_or_handling: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    tool: Mapped["Tool"] = relationship(
        back_populates="usages",
    )
    material: Mapped["Material | None"] = relationship()


class Material(Base, TimestampMixin):
    """Raw material, dye, mordant, or fabric utilized in a craft tradition."""

    __tablename__ = "materials"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    tradition_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("craft_traditions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name_original: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )
    name_normalized_en: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )
    material_type: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    tradition: Mapped["CraftTradition"] = relationship(
        back_populates="materials",
    )
    usages: Mapped[list["MaterialUsage"]] = relationship(
        back_populates="material",
    )


class MaterialUsage(Base, TimestampMixin):
    """Contextual usage, preparation, or application of a craft material."""

    __tablename__ = "material_usages"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    material_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("materials.id", ondelete="RESTRICT"),
        nullable=False,
    )
    tool_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tools.id", ondelete="RESTRICT"),
        nullable=True,
    )
    context_description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    proportions_or_preparation: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    material: Mapped["Material"] = relationship(
        back_populates="usages",
    )
    tool: Mapped["Tool | None"] = relationship()
