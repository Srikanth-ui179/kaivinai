"""Authoritative master /v1 API router.

Aggregates incremental capability routers as they are implemented across stages:
- Stage 09: /v1/auth/* (Authentication & Session Management)
- Stage 14: /v1/ingest/* (Media Ingestion & Integrity Verification)
- Stage 17: /v1/review/* (Epistemic Review Workflows & Canonical Claim Promotion)
"""

from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.ingest import router as ingest_router
from app.api.v1.review import router as review_router

api_v1_router = APIRouter()

# Mount incremental routers
api_v1_router.include_router(auth_router)
api_v1_router.include_router(ingest_router)
api_v1_router.include_router(review_router)
