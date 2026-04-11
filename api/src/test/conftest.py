"""Pytest configuration and shared fixtures."""

import os

import pytest


def pytest_configure(config):
    """Register custom markers and filter warnings."""
    config.addinivalue_line(
        "markers", "integration: marks tests as integration tests (deselect with '-m \"not integration\"')"
    )
    config.addinivalue_line("markers", "slow: marks tests as slow")
    config.addinivalue_line("markers", "unit: marks tests as unit tests")
    config.addinivalue_line("markers", "edge_case: marks tests as edge case tests")
    config.addinivalue_line("markers", "error_handling: marks tests as error handling tests")

    # Filter Pydantic deprecation warnings from dependencies (dspy, langchain, etc.)
    config.addinivalue_line("filterwarnings", "ignore::DeprecationWarning")
    config.addinivalue_line("filterwarnings", "ignore::pydantic.warnings.PydanticDeprecatedSince20")


def pytest_collection_modifyitems(config, items):
    """Skip tests marked `integration` unless INTEGRATION_DB_URL is set.

    Lets the unit-test suite run in CI without a live postgres, while still
    letting developers run `INTEGRATION_DB_URL=postgresql://... pytest -q` to
    exercise the database-dependent paths locally.
    """
    if os.getenv("INTEGRATION_DB_URL"):
        return

    skip_integration = pytest.mark.skip(
        reason="integration tests require INTEGRATION_DB_URL env var pointing at a live postgres"
    )
    for item in items:
        if "integration" in item.keywords:
            item.add_marker(skip_integration)
