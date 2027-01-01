"""Authoritative master /v1 API router.

Aggregates incremental capability routers finalized in Stage 25:
- Stage 09: /v1/auth/* (Authentication & Session Management)
- Stage 14: /v1/ingest/* & /v1/media/* (Media Ingestion, Integrity Verification, Stream Resolution)
- Stage 17: /v1/review/* (Epistemic Review Workflows & Canonical Claim Promotion)
- Stage 20: /v1/claims/* (Knowledge Claims, History, Relationships, Retrieval Search)
- Stage 21 & 22: /v1/qa/* (Grounded Q&A Generation & First-Class Abstention)
- Stage 23: /v1/terms/* (Multilingual Engine & Vernacular Glossary Primary Store)
- Stage 25: /v1/jobs/* (Asynchronous Job Progress & Lifecycle Tracking)
"""

from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.claims import router as claims_router
from app.api.v1.consent import router as consent_router
from app.api.v1.ingest import media_router
from app.api.v1.ingest import router as ingest_router
from app.api.v1.jobs import router as jobs_router
from app.api.v1.lessons import router as lessons_router
from app.api.v1.qa import router as qa_router
from app.api.v1.review import router as review_router
from app.api.v1.terms import router as terms_router

api_v1_router = APIRouter()

# Mount finalized /v1/* routers
api_v1_router.include_router(auth_router)
api_v1_router.include_router(consent_router)
api_v1_router.include_router(ingest_router)
api_v1_router.include_router(media_router)
api_v1_router.include_router(review_router)
api_v1_router.include_router(claims_router)
api_v1_router.include_router(qa_router)
api_v1_router.include_router(terms_router)
api_v1_router.include_router(jobs_router)
api_v1_router.include_router(lessons_router)

