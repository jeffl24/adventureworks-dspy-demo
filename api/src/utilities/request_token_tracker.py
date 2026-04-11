"""Request-scoped token tracking using context variables."""

import contextvars
import logging
from typing import Dict, Optional

logger = logging.getLogger(__name__)


class RequestTokenTracker:
    """Tracks token usage for a single request."""

    def __init__(self):
        self.total_tokens = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.call_count = 0

    def add_usage(self, usage: Dict[str, int]) -> None:
        """Add token usage from an LM call."""
        self.total_tokens += usage.get("total_tokens", 0)
        self.prompt_tokens += usage.get("prompt_tokens", 0)
        self.completion_tokens += usage.get("completion_tokens", 0)
        self.call_count += 1

        logger.debug(
            f"Added token usage: {usage} | "
            f"Running totals: total={self.total_tokens}, "
            f"input={self.prompt_tokens}, output={self.completion_tokens}, calls={self.call_count}"
        )

    def get_totals(self) -> Dict[str, int]:
        """Get current token totals."""
        return {
            "total_tokens": self.total_tokens,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "call_count": self.call_count,
        }


# Context variable to store the current request's token tracker
_request_token_tracker: contextvars.ContextVar[Optional[RequestTokenTracker]] = (
    contextvars.ContextVar("request_token_tracker", default=None)
)


def create_request_token_tracker() -> RequestTokenTracker:
    """Create and set a new token tracker for the current request."""
    tracker = RequestTokenTracker()
    _request_token_tracker.set(tracker)
    logger.debug("Created new request token tracker")
    return tracker


def get_request_token_tracker() -> Optional[RequestTokenTracker]:
    """Get the current request's token tracker."""
    return _request_token_tracker.get()


def add_token_usage(usage: Dict[str, int]) -> bool:
    """Add token usage to the current request's tracker.

    Returns:
        bool: True if tokens were added successfully, False if no tracker found
    """
    tracker = get_request_token_tracker()
    if tracker:
        tracker.add_usage(usage)
        return True
    else:
        logger.warning("No request token tracker found - tokens will not be recorded!")
        return False


def get_request_token_totals() -> Dict[str, int]:
    """Get token totals for the current request.

    Returns:
        Dict with token counts, or zeros if no tracker found
    """
    tracker = get_request_token_tracker()
    if tracker:
        return tracker.get_totals()
    else:
        logger.warning("No request token tracker found when getting totals")
        return {
            "total_tokens": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "call_count": 0,
        }
