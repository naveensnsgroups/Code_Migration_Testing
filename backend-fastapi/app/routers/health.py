"""Health check: GET / (the Express server's root route)."""

from __future__ import annotations

from fastapi import APIRouter

from app.errors import ExpressJSONResponse

router = APIRouter()


@router.get("/")
async def health_check() -> ExpressJSONResponse:
    return ExpressJSONResponse(
        {"success": True, "message": "Personal Details API is running."}
    )
