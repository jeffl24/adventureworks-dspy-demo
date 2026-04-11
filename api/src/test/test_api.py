"""Simple API tests for public endpoints."""

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.security import HTTPBearer
from fastapi.testclient import TestClient

security = HTTPBearer(auto_error=True)


def _create_minimal_app() -> FastAPI:
    """Create a minimal app with public routes only (no DB/lifespan)."""
    app = FastAPI()

    @app.get("/status")
    async def status() -> dict:
        return {"message": "UP"}

    @app.get("/")
    async def root() -> dict:
        return {"message": "AdventureWorks DSPy demo API"}

    # Protected route example (mirrors /private/check_jwt - requires Bearer token)
    protected = APIRouter(prefix="/private", dependencies=[Depends(security)])

    @protected.get("/check_jwt")
    async def check_jwt() -> dict:
        return {"message": "JWT is valid"}

    app.include_router(protected)

    return app


@pytest.fixture
def client() -> TestClient:
    """Test client for the minimal API app."""
    return TestClient(_create_minimal_app())


def test_status_returns_200(client: TestClient) -> None:
    """GET /status returns 200 and UP message."""
    response = client.get("/status")
    assert response.status_code == 200
    assert response.json() == {"message": "UP"}


def test_root_returns_200(client: TestClient) -> None:
    """GET / returns 200 and greeting message."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert "message" in data
    assert "AdventureWorks" in data["message"]


def test_status_content_type(client: TestClient) -> None:
    """GET /status returns JSON."""
    response = client.get("/status")
    assert "application/json" in response.headers.get("content-type", "")


def test_protected_route_rejects_without_token(client: TestClient) -> None:
    """GET /private/check_jwt without Authorization header is rejected.

    FastAPI's HTTPBearer returns 403 in older versions and 401 in newer
    versions — either is a valid unauthenticated response. What matters
    is that the route is not reachable without a bearer.
    """
    response = client.get("/private/check_jwt")
    assert response.status_code in (401, 403)
