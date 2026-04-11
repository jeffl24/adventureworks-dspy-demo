"""Tests for JWT validation (Django SimpleJWT mode)."""

import time
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from jose import jwt
from starlette.requests import Request

from src.app_config.settings import Settings
from src.utilities.jwt import verify_token


def _make_django_token(
    secret: str,
    username: str = "testuser",
    user_id: int = 42,
    exp_offset_secs: int = 3600,
) -> str:
    """Create a Django-style JWT (HS256) with username and user_id claims."""
    now = int(time.time())
    payload = {
        "user_id": user_id,
        "username": username,
        "token_type": "access",
        "exp": now + exp_offset_secs,
        "iat": now,
        "jti": "test-jti",
    }
    return jwt.encode(payload, secret, algorithm="HS256")


@pytest.fixture
def django_settings() -> Settings:
    """Settings for Django JWT mode."""
    return Settings(
        jwt_auth_mode="django",
        jwt_secret_key="django-secret-key-123",
        jwt_algorithm="HS256",
    )


@pytest.fixture
def mock_request() -> Request:
    """Minimal request for JWT tests."""
    req = MagicMock(spec=Request)
    req.method = "GET"
    req.state = MagicMock()
    return req


@pytest.mark.asyncio
async def test_django_valid_token_sets_claims(
    django_settings: Settings,
    mock_request: Request,
) -> None:
    """Valid Django token with username claim is accepted and claims are set."""
    token = _make_django_token(django_settings.jwt_secret_key, username="alice")
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    with patch("src.utilities.jwt.get_settings", return_value=django_settings):
        await verify_token(mock_request, creds)

    assert mock_request.state.claims["username"] == "alice"
    assert mock_request.state.claims["user_id"] == 42


@pytest.mark.asyncio
async def test_django_invalid_signature_raises_401(
    django_settings: Settings,
    mock_request: Request,
) -> None:
    """Token signed with wrong secret raises 401."""
    token = _make_django_token("wrong-secret", username="alice")
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    with patch("src.utilities.jwt.get_settings", return_value=django_settings):
        with pytest.raises(HTTPException) as exc_info:
            await verify_token(mock_request, creds)

    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_django_expired_token_raises_401(
    django_settings: Settings,
    mock_request: Request,
) -> None:
    """Expired token raises 401."""
    token = _make_django_token(
        django_settings.jwt_secret_key,
        username="alice",
        exp_offset_secs=-3600,
    )
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    with patch("src.utilities.jwt.get_settings", return_value=django_settings):
        with pytest.raises(HTTPException) as exc_info:
            await verify_token(mock_request, creds)

    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_django_missing_secret_key_raises_401(
    mock_request: Request,
) -> None:
    """Django mode without JWT_SECRET_KEY raises 401."""
    settings = Settings(jwt_auth_mode="django", jwt_secret_key="")
    token = _make_django_token("any-secret", username="alice")
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    with patch("src.utilities.jwt.get_settings", return_value=settings):
        with pytest.raises(HTTPException) as exc_info:
            await verify_token(mock_request, creds)

    assert exc_info.value.status_code == 401
    assert "JWT_SECRET_KEY" in exc_info.value.detail


@pytest.mark.asyncio
async def test_django_username_fallback_from_sub(
    django_settings: Settings,
    mock_request: Request,
) -> None:
    """When username is missing, sub is used as fallback."""
    now = int(time.time())
    payload = {
        "sub": "bob",
        "user_id": 1,
        "token_type": "access",
        "exp": now + 3600,
        "iat": now,
    }
    token = jwt.encode(payload, django_settings.jwt_secret_key, algorithm="HS256")
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    with patch("src.utilities.jwt.get_settings", return_value=django_settings):
        await verify_token(mock_request, creds)

    assert mock_request.state.claims["username"] == "bob"


@pytest.mark.asyncio
async def test_django_username_fallback_from_user_id(
    django_settings: Settings,
    mock_request: Request,
) -> None:
    """When username and sub are missing, user_id is used as fallback."""
    now = int(time.time())
    payload = {
        "user_id": 99,
        "token_type": "access",
        "exp": now + 3600,
        "iat": now,
    }
    token = jwt.encode(payload, django_settings.jwt_secret_key, algorithm="HS256")
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    with patch("src.utilities.jwt.get_settings", return_value=django_settings):
        await verify_token(mock_request, creds)

    assert mock_request.state.claims["username"] == "99"
