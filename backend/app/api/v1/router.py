"""Authoritative master /v1 API router.

Aggregates incremental capability routers as they are implemented across stages:
- Stage 09: /v1/auth/* (Authentication & Session Management)
"""

from fastapi import APIRouter

from app.api.v1.auth import router as auth_router

api_v1_router = APIRouter()

# Mount incremental routers
api_v1_router.include_router(auth_router)
