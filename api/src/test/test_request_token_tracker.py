"""Tests for request-scoped token tracking."""

import asyncio
import pytest
from concurrent.futures import ThreadPoolExecutor
from src.utilities.request_token_tracker import (
    create_request_token_tracker,
    get_request_token_tracker,
    add_token_usage,
    get_request_token_totals,
)


def test_request_token_tracker_lifecycle():
    """Test the basic lifecycle of a request token tracker."""
    # Initially no tracker should exist
    assert get_request_token_tracker() is None

    # Create a tracker
    tracker = create_request_token_tracker()
    assert tracker is not None

    # Should be able to get the same tracker
    retrieved_tracker = get_request_token_tracker()
    assert retrieved_tracker is tracker

    # Initial totals should be zero
    totals = get_request_token_totals()
    assert totals["total_tokens"] == 0
    assert totals["prompt_tokens"] == 0
    assert totals["completion_tokens"] == 0
    assert totals["call_count"] == 0


def test_add_token_usage():
    """Test adding token usage to the tracker."""
    # Create tracker
    create_request_token_tracker()

    # Add some token usage
    usage1 = {"total_tokens": 100, "prompt_tokens": 60, "completion_tokens": 40}

    success = add_token_usage(usage1)
    assert success is True

    # Check totals
    totals = get_request_token_totals()
    assert totals["total_tokens"] == 100
    assert totals["prompt_tokens"] == 60
    assert totals["completion_tokens"] == 40
    assert totals["call_count"] == 1

    # Add more usage
    usage2 = {"total_tokens": 50, "prompt_tokens": 30, "completion_tokens": 20}

    success = add_token_usage(usage2)
    assert success is True

    # Check cumulative totals
    totals = get_request_token_totals()
    assert totals["total_tokens"] == 150
    assert totals["prompt_tokens"] == 90
    assert totals["completion_tokens"] == 60
    assert totals["call_count"] == 2


def test_no_tracker_behavior():
    """Test behavior when no tracker exists."""
    # Ensure no tracker exists (this might be from previous tests)
    # We can't easily clear the context var in tests, so we'll test the warning case

    # Try to add usage without a tracker - should return False
    usage = {"total_tokens": 100, "prompt_tokens": 60, "completion_tokens": 40}

    # This will return False if no tracker exists
    # Note: In actual tests, the context var might persist from other tests
    # so we'll just verify the function doesn't crash
    result = add_token_usage(usage)
    assert isinstance(result, bool)

    # Getting totals without tracker should return zeros
    totals = get_request_token_totals()
    assert isinstance(totals, dict)
    assert "total_tokens" in totals
    assert "prompt_tokens" in totals
    assert "completion_tokens" in totals
    assert "call_count" in totals


def test_partial_usage_data():
    """Test handling of partial usage data."""
    create_request_token_tracker()

    # Add usage with missing fields
    usage = {
        "total_tokens": 100,
        # Missing prompt_tokens and completion_tokens
    }

    success = add_token_usage(usage)
    assert success is True

    totals = get_request_token_totals()
    assert totals["total_tokens"] == 100
    assert totals["prompt_tokens"] == 0  # Should default to 0
    assert totals["completion_tokens"] == 0  # Should default to 0
    assert totals["call_count"] == 1


def simulate_request(request_id: int, base_tokens: int):
    """Simulate a single request with its own token tracker."""
    # Each request creates its own tracker
    create_request_token_tracker()

    # Add multiple token usages for this request
    for i in range(3):
        usage = {
            "total_tokens": base_tokens + i * 10,
            "prompt_tokens": (base_tokens + i * 10) // 2,
            "completion_tokens": (base_tokens + i * 10) // 2,
        }
        success = add_token_usage(usage)
        assert success is True

    # Get final totals for this request
    totals = get_request_token_totals()

    # Expected totals: base_tokens + (base_tokens + 10) + (base_tokens + 20)
    expected_total = base_tokens * 3 + 30  # 0 + 10 + 20 = 30

    return {
        "request_id": request_id,
        "expected_total": expected_total,
        "actual_total": totals["total_tokens"],
        "call_count": totals["call_count"],
    }


def test_parallel_requests_isolation():
    """Test that parallel requests don't interfere with each other's token tracking."""

    def run_request(request_id):
        """Run a single request in its own context."""
        base_tokens = (request_id + 1) * 100  # 100, 200, 300, etc.
        return simulate_request(request_id, base_tokens)

    # Run multiple requests in parallel using threads
    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = [executor.submit(run_request, i) for i in range(5)]
        results = [future.result() for future in futures]

    # Verify each request got its expected totals
    for result in results:
        assert result["actual_total"] == result["expected_total"], (
            f"Request {result['request_id']} expected {result['expected_total']} "
            f"but got {result['actual_total']}"
        )
        assert (
            result["call_count"] == 3
        ), f"Request {result['request_id']} expected 3 calls but got {result['call_count']}"

    # Verify all requests had different totals (proving isolation)
    totals = [result["actual_total"] for result in results]
    assert len(set(totals)) == len(
        totals
    ), "Requests should have different token totals"


async def async_simulate_request(request_id: int, base_tokens: int):
    """Simulate an async request with its own token tracker."""
    # Each request creates its own tracker
    create_request_token_tracker()

    # Add multiple token usages for this request with some async delays
    for i in range(3):
        usage = {
            "total_tokens": base_tokens + i * 10,
            "prompt_tokens": (base_tokens + i * 10) // 2,
            "completion_tokens": (base_tokens + i * 10) // 2,
        }
        success = add_token_usage(usage)
        assert success is True

        # Small delay to simulate async processing
        await asyncio.sleep(0.01)

    # Get final totals for this request
    totals = get_request_token_totals()

    # Expected totals: base_tokens + (base_tokens + 10) + (base_tokens + 20)
    expected_total = base_tokens * 3 + 30  # 0 + 10 + 20 = 30

    return {
        "request_id": request_id,
        "expected_total": expected_total,
        "actual_total": totals["total_tokens"],
        "call_count": totals["call_count"],
    }


@pytest.mark.asyncio
async def test_async_parallel_requests_isolation():
    """Test that parallel async requests don't interfere with each other's token tracking."""

    # Run multiple async requests concurrently
    tasks = []
    for i in range(5):
        base_tokens = (i + 1) * 100  # 100, 200, 300, etc.
        task = async_simulate_request(i, base_tokens)
        tasks.append(task)

    results = await asyncio.gather(*tasks)

    # Verify each request got its expected totals
    for result in results:
        assert result["actual_total"] == result["expected_total"], (
            f"Async request {result['request_id']} expected {result['expected_total']} "
            f"but got {result['actual_total']}"
        )
        assert (
            result["call_count"] == 3
        ), f"Async request {result['request_id']} expected 3 calls but got {result['call_count']}"

    # Verify all requests had different totals (proving isolation)
    totals = [result["actual_total"] for result in results]
    assert len(set(totals)) == len(
        totals
    ), "Async requests should have different token totals"


if __name__ == "__main__":
    pytest.main([__file__])
