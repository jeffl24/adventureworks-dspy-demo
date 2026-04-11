"""Token tracking callback for automatic DSPy LM call monitoring via request-scoped tracking."""

import logging
from typing import Dict, Any, Optional

from dspy.utils.callback import BaseCallback

from src.app_config.environment import ENABLE_TRACING
from src.utilities.request_token_tracker import add_token_usage

logger = logging.getLogger(__name__)


class TokenTrackingCallback(BaseCallback):
    """
    Automatically tracks token usage from DSPy LM calls using request-scoped tracking.

    This callback hooks into every LM call made by DSPy modules and:
    1. Captures LM instances during on_lm_start to access their history
    2. Extracts token usage from the LM's history in on_lm_end
    3. Adds token usage to the current request's token tracker

    In DSPy 3.0.0b1, the callback receives processed outputs rather than raw
    LiteLLM responses, so we access usage data through the LM's history.
    """

    def __init__(self):
        super().__init__()
        # Store LM instances by call_id to access usage data
        self._call_instances = {}

    def on_lm_start(
        self,
        call_id: str,
        instance: Any,
        inputs: Dict[str, Any],
    ):
        """
        Called when an LM call starts. Store the instance for later use.

        Args:
            call_id: Unique identifier for this LM call
            instance: The LM instance making the call
            inputs: The inputs to the LM call
        """
        logger.debug(
            f"TokenTrackingCallback.on_lm_start called with call_id: {call_id}"
        )
        # Store the LM instance so we can access its history in on_lm_end
        self._call_instances[call_id] = instance

    def on_lm_end(
        self,
        call_id: str,
        outputs: Optional[Any],
        exception: Optional[Exception] = None,
    ):
        """
        Called after every LM call completes.

        Args:
            call_id: Unique identifier for this LM call
            outputs: The processed outputs from DSPy (typically a list of strings)
            exception: Any exception that occurred (if any)
        """
        logger.debug(f"TokenTrackingCallback.on_lm_end called with call_id: {call_id}")

        if exception:
            logger.debug(
                f"LM call {call_id} had exception, skipping token tracking: {exception}"
            )
            return

        if outputs is None:
            logger.debug(f"LM call {call_id} had no outputs, skipping token tracking")
            return

        try:
            logger.debug(f"Processing token tracking for call {call_id}")

            # Get the LM instance and extract usage from its history
            instance = self._call_instances.pop(call_id, None)
            if not instance:
                logger.warning(f"No LM instance found for call {call_id}")
                return

            usage = self._extract_usage_from_lm_history(instance)
            if not usage:
                logger.info(
                    f"No usage information found in LM history for call {call_id}"
                )
                return

            logger.info(f"Extracted token usage for call {call_id}: {usage}")

            # Add tokens to the request-scoped tracker
            success = add_token_usage(usage)
            if success:
                logger.info(
                    f"Successfully added token usage to request tracker: {usage}"
                )
            else:
                logger.warning(
                    "No request token tracker found for token tracking - tokens will not be recorded!"
                )

        except Exception as e:
            logger.error(
                f"Error in token tracking callback for call {call_id}: {e}",
                exc_info=True,
            )
        finally:
            # Clean up the stored instance even if there was an error
            self._call_instances.pop(call_id, None)

    def _extract_usage_from_lm_history(self, instance: Any) -> Optional[Dict[str, int]]:
        """
        Extract token usage from the LM instance's history.

        DSPy stores usage information in the LM's history as:
        entry = {"usage": dict(response.usage), ...}

        Args:
            instance: The LM instance with history

        Returns:
            Dictionary with token counts or None if not available
        """
        try:
            if not hasattr(instance, "history") or not instance.history:
                logger.debug("LM instance has no history")
                return None

            # Get the most recent history entry (the current call)
            latest_entry = instance.history[-1]
            usage_dict = latest_entry.get("usage", {})

            if not usage_dict:
                logger.debug("No usage data in latest history entry")
                return None

            logger.debug(f"Found usage in LM history: {usage_dict}")

            # Extract standard LiteLLM token fields
            total_tokens = usage_dict.get("total_tokens", 0)
            prompt_tokens = usage_dict.get("prompt_tokens", 0)
            completion_tokens = usage_dict.get("completion_tokens", 0)

            if total_tokens > 0:
                result = {
                    "total_tokens": total_tokens,
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                }
                logger.debug(
                    f"Successfully extracted token usage from LM history: {result}"
                )
                return result
            else:
                logger.debug("Total tokens is 0 in LM history")

        except Exception as e:
            logger.error(f"Could not extract usage from LM history: {e}", exc_info=True)

        return None
