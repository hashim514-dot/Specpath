"""FastAPI dependencies and pluggable access-control integration point.

Authentication provider selection is an unresolved SRS Appendix B decision.
This dependency enforces explicit user identity without insecure anonymous bypasses
and provides a single substitution point to replace with verified JWT/session auth
once the authentication provider is finalized.
"""

from __future__ import annotations

import uuid

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db import UserModel, get_db_session
from app.services import GeminiLlmClient, LlmClient


def get_current_user_id(
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    session: Session = Depends(get_db_session),
) -> uuid.UUID:
    """Resolve and verify the acting learner's user UUID.

    Rejects missing, malformed, or unknown user identifiers with 401 Unauthorized.
    """
    if not x_user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required: missing X-User-Id header.",
        )

    try:
        user_uuid = uuid.UUID(x_user_id.strip())
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication failed: invalid user identifier format.",
        ) from exc

    user = session.get(UserModel, user_uuid)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication failed: unknown user.",
        )

    return user.id


def get_llm_client() -> LlmClient:
    """Return configured Gemini LlmClient instance (replaceable in tests)."""
    return GeminiLlmClient(
        api_key=settings.gemini_api_key,
        model=settings.gemini_model,
    )

