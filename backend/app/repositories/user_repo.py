"""User Repository for Identity and Account Persistence.

Translates between SQLAlchemy ORM persistence models and pure domain entities.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.identity import User as UserORM
from app.domain.base import generate_uuid7
from app.domain.identity import User, UserRole


def _to_domain_user(orm: UserORM) -> User:
    return User(
        id=orm.id,
        email=orm.email,
        username=orm.username,
        role=UserRole(orm.role),
        is_active=orm.is_active,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


class UserRepository:
    """Async repository for User Account persistence."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_user(
        self,
        email: str,
        username: str,
        hashed_password: str,
        role: UserRole = UserRole.LEARNER,
        is_active: bool = True,
        user_id: uuid.UUID | None = None,
    ) -> User:
        """Create and persist a new user account."""
        domain_entity = User(
            id=user_id or generate_uuid7(),
            email=email,
            username=username,
            role=role,
            is_active=is_active,
        )
        orm = UserORM(
            id=domain_entity.id,
            email=domain_entity.email,
            username=domain_entity.username,
            hashed_password=hashed_password,
            role=domain_entity.role.value,
            is_active=is_active,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_user(orm)

    async def get_user(self, user_id: uuid.UUID) -> User | None:
        """Fetch user by ID."""
        stmt = select(UserORM).where(UserORM.id == user_id)
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_user(orm) if orm else None

    async def get_user_by_email(self, email: str) -> User | None:
        """Fetch user by unique email address."""
        stmt = select(UserORM).where(UserORM.email == email.strip().lower())
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_user(orm) if orm else None

    async def get_user_by_username(self, username: str) -> User | None:
        """Fetch user by unique username."""
        stmt = select(UserORM).where(UserORM.username == username.strip())
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_user(orm) if orm else None

    async def get_hashed_password_for_user(self, user_id: uuid.UUID) -> str | None:
        """Fetch password hash for authentication without leaking it into domain entity."""
        stmt = select(UserORM.hashed_password).where(UserORM.id == user_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()
