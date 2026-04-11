"""Pytest configuration and shared fixtures."""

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
