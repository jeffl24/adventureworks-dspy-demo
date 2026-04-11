from abc import abstractmethod
from typing import Any, Awaitable, Callable, Optional
import logging
import time

import dspy
from dspy.dsp.utils import asyncio
from dspy.streaming import StreamListener
from dspy import settings
from dspy.streaming import StatusMessage
from dspy.streaming.messages import sync_send_to_stream

from src.agents.status_messages import AgentStatusMessageProvider
from src.utilities.token_callback import TokenTrackingCallback
from src.agents.agent_base.logging_utils import create_agent_logger


class AgentPrediction(dspy.Prediction):
    """
    Standardized prediction class for agent responses that extends dspy.Prediction
    with guaranteed fields for planner consumption.
    """

    standard_fields = ["success", "agent_answer", "error", "summary"]

    def __init__(self, prediction: Optional[dspy.Prediction] = None, **kwargs):
        # Initialize with empty store if no prediction provided
        if prediction is not None:
            # Copy all attributes from the original prediction
            super().__init__(**prediction._store)
        else:
            super().__init__()

        # Add standard expected fields with defaults
        self.success = kwargs.get("success", True)
        self.agent_answer = kwargs.get("agent_answer", None)
        self.error = kwargs.get("error", None)
        self.summary = kwargs.get("summary", "Agent execution completed")

        # Preserve any additional agent-specific results
        for key, value in kwargs.items():
            if key not in self.standard_fields:
                setattr(self, key, value)

    def get_detailed_results(self) -> dict:
        """
        Backward compatibility method that returns non-standard fields as a dictionary.
        This maintains compatibility with existing planner code that expects a results dict.
        """
        if hasattr(self, "_store"):
            return {
                k: v for k, v in self._store.items() if k not in self.standard_fields
            }
        return {}

    @classmethod
    def from_prediction(
        cls, prediction: dspy.Prediction, **kwargs
    ) -> "AgentPrediction":
        """Create AgentPrediction from a DSPy prediction with standardized fields"""
        return cls(prediction=prediction, **kwargs)

    @classmethod
    def create_success(
        cls,
        prediction: Optional[dspy.Prediction] = None,
        agent_answer: Optional[str] = None,
        **kwargs,
    ) -> "AgentPrediction":
        """Create a successful AgentPrediction"""
        return cls(
            prediction=prediction, success=True, agent_answer=agent_answer, **kwargs
        )

    @classmethod
    def create_error(
        cls, error: str, prediction: Optional[dspy.Prediction] = None, **kwargs
    ) -> "AgentPrediction":
        """Create an error AgentPrediction"""
        return cls(prediction=prediction, success=False, error=error, **kwargs)


class DSPyAgentBase(dspy.Module):
    """Base class for all DSPy agents."""

    included_tools_response: list[str] = list()
    steps_limit: int = 0
    stream_listeners: list[StreamListener] = list()
    tool_output_data_format: str = ""
    data_key: str = ""
    result_accessor: str = ""

    async def streamify(self) -> Callable[[Any, Any], Awaitable[Any]]:
        """Streamify the agent. Can streamify both sync and async agents."""
        if hasattr(self, "aforward") and callable(self.aforward):  # type: ignore
            is_async_program = True
        else:
            is_async_program = False
        return dspy.streamify(
            self,
            stream_listeners=self.stream_listeners,
            async_streaming=True,
            is_async_program=is_async_program,
            status_message_provider=AgentStatusMessageProvider(
                self.tool_output_data_format
            ),
            include_final_prediction_in_output_stream=True,
        )

    def forward(self, *args, **kwargs) -> AgentPrediction:
        """
        Synchronous wrapper of aforward used for evaluation and optimization
        """
        return asyncio.run(self.acall(*args, **kwargs))

    def map_datum(self, tool_name: str) -> str | None:
        """
        Map a tool name to a datum for the frontend client.
        e.g.
            "gitlab_api_request" -> "requests"
            "query_sql" -> "queries"
            "vector_search" -> "sources"
        """
        return self.data_map.get(tool_name)

    def __init__(self):
        super().__init__()
        # Add automatic token tracking callback to all DSPy agents
        if not hasattr(self, "callbacks"):
            self.callbacks = []

        token_callback = TokenTrackingCallback()
        self.callbacks.append(token_callback)

        # Create a properly namespaced logger for this agent
        self.logger = create_agent_logger(self.__class__)

        # Log initialization with configuration
        self.logger.info(f"Initializing {self.__class__.__name__}")
        self.logger.debug(f"  Module: {self.__class__.__module__}")
        self.logger.debug(f"  Callbacks: {len(self.callbacks)}")
        self.logger.debug(f"Added TokenTrackingCallback to {self.__class__.__name__}")

    @property
    @abstractmethod
    def data_map(self) -> dict[str, str]:
        """
        Map of tool names to datum names used by frontend client.
        """
        ...

    @property
    @abstractmethod
    def lm(self) -> dspy.LM:
        """Get a dedicated LM configuration for agent operations."""
        ...

    @property
    def model_id(self) -> str:
        """Get the model name of the LM configuration for agent operations."""
        return self.lm.model

    @property
    def temperature(self) -> float | None:
        """Get the temperature of the LM configuration for agent operations."""
        if not hasattr(self, "_temperature"):
            self._temperature = self.lm.kwargs.get("temperature")
        return self._temperature

    @property
    def max_tokens(self) -> int | None:
        """Get the max tokens of the LM configuration for agent operations."""
        if not hasattr(self, "_max_tokens"):
            self._max_tokens = self.lm.kwargs.get("max_tokens")
        return self._max_tokens  # type: ignore

    @property
    def cache(self) -> bool:
        return self.lm.cache

    @property
    def cache_in_memory(self) -> bool:
        return self.lm.cache_in_memory

    @property
    def trace_data(self) -> dict:
        """Returns a dictionary of the agent's LM configuration to include in traces."""
        return {
            "model_id": self.model_id,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "cache": self.cache,
            "cache_in_memory": self.cache_in_memory,
        }

    def _log_method_entry(self, method_name: str, **kwargs):
        """
        Helper to log method entry with parameters.

        Args:
            method_name: Name of the method being entered
            **kwargs: Parameters to log
        """
        self.logger.info(f"→ {self.__class__.__name__}.{method_name}()")
        if kwargs:
            # Filter sensitive data
            safe_params = self._sanitize_params(kwargs)
            self.logger.debug(f"  Params: {safe_params}")

    def _log_method_exit(self, method_name: str, result: Any = None, duration: float = None):
        """
        Helper to log method exit with result summary.

        Args:
            method_name: Name of the method being exited
            result: The result object
            duration: Execution time in seconds
        """
        duration_str = f" ({duration:.2f}s)" if duration else ""
        self.logger.info(f"← {self.__class__.__name__}.{method_name}(){duration_str}")

        if result and hasattr(result, 'summary'):
            summary = result.summary
            summary_str = summary[:100] + "..." if len(summary) > 100 else summary
            self.logger.debug(f"  Summary: {summary_str}")

    def _log_error(self, method_name: str, error: Exception):
        """
        Helper to log errors consistently.

        Args:
            method_name: Name of the method where error occurred
            error: The exception that was raised
        """
        self.logger.error(
            f"✗ {self.__class__.__name__}.{method_name}() failed: {error}",
            exc_info=True,
            extra={
                'agent_class': self.__class__.__name__,
                'method': method_name,
                'error_type': type(error).__name__
            }
        )

    def _sanitize_params(self, params: dict) -> dict:
        """
        Remove or truncate sensitive/large parameters for safe logging.

        Args:
            params: Dictionary of parameters

        Returns:
            Sanitized dictionary safe for logging
        """
        sanitized = {}
        sensitive_keys = {'password', 'token', 'api_key', 'secret', 'key', 'auth'}

        for key, value in params.items():
            # Check for sensitive keys
            if any(sk in key.lower() for sk in sensitive_keys):
                sanitized[key] = "***REDACTED***"
            # Truncate long strings
            elif isinstance(value, str) and len(value) > 200:
                sanitized[key] = value[:200] + f"... ({len(value)} chars)"
            # Show length for large collections
            elif isinstance(value, (list, dict)) and len(value) > 10:
                sanitized[key] = f"<{type(value).__name__} with {len(value)} items>"
            # Handle objects with meaningful string representation
            elif hasattr(value, '__class__') and not isinstance(value, (str, int, float, bool, type(None))):
                class_name = value.__class__.__name__
                sanitized[key] = f"<{class_name} object>"
            else:
                sanitized[key] = value

        return sanitized

    def emit_status(self, message: Any) -> None:
        """
        Emit a custom status/progress message during agent execution.

        This allows agents to send progress events to the UI through
        the existing streaming infrastructure.
        """
        stream = settings.send_stream
        if stream is not None:
            status_message = StatusMessage(message=message)
            sync_send_to_stream(stream, status_message)
