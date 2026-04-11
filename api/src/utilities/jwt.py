"""
JWT Validation — supports local (dev), Django SimpleJWT, and Cognito (future).

Modes:
- local: No signature verification; accepts any JWT or no token (mock user)
- django: Verifies tokens signed with JWT_SECRET_KEY (Django SECRET_KEY); expects username claim
- cognito: (future) Cognito JWKS validation
"""

import logging
import time
from typing import Optional

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from src.app_config.settings import get_settings

CLOCK_SKEW_SECS = 300  # allow 5m clock skew

logger = logging.getLogger(__name__)

# Make HTTPBearer optional for local development
requires_jwt = Depends(HTTPBearer(auto_error=False))


def _extract_username(claims: dict) -> str:
    """Extract username from claims. Django: username; fallbacks: sub, user_id."""
    return (
        claims.get("username")
        or claims.get("sub")
        or (str(claims["user_id"]) if claims.get("user_id") is not None else "unknown")
    )


def _verify_django_token(token: str, secret_key: str, algorithm: str) -> dict:
    """
    Verify JWT signed by Django SimpleJWT (HS256).
    Validates signature and exp claim.
    python-jose does not support leeway; use options for verify_exp only.
    """
    claims = jwt.decode(
        token,
        secret_key,
        algorithms=[algorithm],
        options={"verify_exp": True, "verify_iat": False},
    )
    return claims


def _verify_local_token(token: str) -> dict:
    """Parse JWT without signature verification (local dev only)."""
    logger.debug("Local mode: skipping JWT signature verification")
    claims = jwt.get_unverified_claims(token)
    # Basic expiry check
    now = int(time.time())
    exp = claims.get("exp")
    if isinstance(exp, (int, float)) and now > (int(exp) + CLOCK_SKEW_SECS):
        raise JWTError("JWT expired")
    return claims


async def verify_token(
    request: Request, credentials: Optional[HTTPAuthorizationCredentials] = requires_jwt
) -> None:
    """
    FastAPI dependency to validate Authorization: Bearer <token>.
    On success, attaches claims to request.state.claims with username set.
    """
    # Skip JWT verification for OPTIONS requests (CORS preflight)
    if request.method == "OPTIONS":
        return

    settings = get_settings()
    auth_mode = (settings.jwt_auth_mode or "local").lower()
    credentials_exception = HTTPException(
        status_code=401, detail="Could not validate credentials"
    )

    # No token provided
    if not credentials:
        if auth_mode == "local":
            logger.debug("Local mode: No token provided, using mock user")
            request.state.claims = {
                "username": "local_user",
                "sub": "local_user",
                "custom:access": "{}",
            }
            return
        credentials_exception.detail = "Authorization header missing"
        raise credentials_exception

    token = credentials.credentials

    try:
        if auth_mode == "django":
            secret_key = settings.jwt_secret_key
            if not secret_key:
                raise ValueError(
                    "JWT_SECRET_KEY is required when JWT_AUTH_MODE=django. "
                    "Use the same secret as Django SECRET_KEY."
                )
            claims = _verify_django_token(
                token, secret_key, settings.jwt_algorithm or "HS256"
            )
        elif auth_mode == "cognito":
            # Future: Cognito JWKS validation
            logger.warning("JWT_AUTH_MODE=cognito not yet implemented, falling back to local")
            claims = _verify_local_token(token)
        else:
            # local or unknown
            claims = _verify_local_token(token)

        username = _extract_username(claims)
        request.state.claims = dict(claims)
        request.state.claims["username"] = username
        logger.info(f"Validated JWT for {username} (mode={auth_mode})")

    except JWTError as e:
        credentials_exception.detail = str(e)
        raise credentials_exception
    except ValueError as e:
        credentials_exception.detail = str(e)
        raise credentials_exception
