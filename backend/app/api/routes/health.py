"""Health check endpoint (SDD 6.9 / SRS Table 18)."""

from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "specpath-api"}
