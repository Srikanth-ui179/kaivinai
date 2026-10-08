# Kaivinai Backend Monolith

Authoritative FastAPI backend service for the Kaivinai platform.

## Architecture Guidelines
- Modular monolith structured according to Phase 14 specifications.
- Pure domain models in `app/domain/` are decoupled from SQLAlchemy ORM entities in `app/db/models/`.
- External AI model capabilities are accessed strictly via Phase 9 capability interfaces in `app/adapters/`.
- External wire schemas strictly conform to `docs/API_CONTRACTS.md`.
