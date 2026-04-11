"""
Logging utilities for DSPy agents with automatic parameter tracking and structured logging.
"""
import logging
import time
import inspect
from functools import wraps
from typing import Any, Callable

logger = logging.getLogger(__name__)


def log_agent_method(func: Callable) -> Callable:
    """
    Decorator to log agent method calls with class, method name, and parameters.

    Automatically logs:
    - Method entry with class name and parameters
    - Method exit with duration and result summary
    - Errors with full traceback

    Works with both async and sync methods.
    """

    @wraps(func)
    async def async_wrapper(self, *args, **kwargs):
        class_name = self.__class__.__name__
        method_name = func.__name__

        # Get function signature for parameter names
        sig = inspect.signature(func)
        try:
            bound_args = sig.bind(self, *args, **kwargs)
            bound_args.apply_defaults()

            # Format parameters (exclude 'self')
            params = {k: v for k, v in bound_args.arguments.items() if k != 'self'}
            params_str = _format_params(params)
        except Exception as e:
            logger.debug(f"Could not bind arguments for {class_name}.{method_name}: {e}")
            params_str = f"args={args}, kwargs={kwargs}"

        # Use agent's logger if available, otherwise use module logger
        agent_logger = getattr(self, 'logger', logging.getLogger(self.__class__.__module__))

        agent_logger.info(f"▶ {class_name}.{method_name}() called")
        agent_logger.debug(f"  Parameters: {params_str}")

        start_time = time.time()
        try:
            result = await func(self, *args, **kwargs)
            duration = time.time() - start_time

            # Log result summary
            result_summary = _get_result_summary(result)
            agent_logger.info(f"✓ {class_name}.{method_name}() completed in {duration:.2f}s")
            agent_logger.debug(f"  Result: {result_summary}")

            return result

        except Exception as e:
            duration = time.time() - start_time
            agent_logger.error(
                f"✗ {class_name}.{method_name}() failed after {duration:.2f}s: {e}",
                exc_info=True,
                extra={
                    'agent_class': class_name,
                    'method': method_name,
                    'error_type': type(e).__name__,
                    'duration': duration
                }
            )
            raise

    @wraps(func)
    def sync_wrapper(self, *args, **kwargs):
        """Synchronous version of the wrapper"""
        class_name = self.__class__.__name__
        method_name = func.__name__

        sig = inspect.signature(func)
        try:
            bound_args = sig.bind(self, *args, **kwargs)
            bound_args.apply_defaults()
            params = {k: v for k, v in bound_args.arguments.items() if k != 'self'}
            params_str = _format_params(params)
        except Exception as e:
            logger.debug(f"Could not bind arguments for {class_name}.{method_name}: {e}")
            params_str = f"args={args}, kwargs={kwargs}"

        agent_logger = getattr(self, 'logger', logging.getLogger(self.__class__.__module__))

        agent_logger.info(f"▶ {class_name}.{method_name}() called")
        agent_logger.debug(f"  Parameters: {params_str}")

        start_time = time.time()
        try:
            result = func(self, *args, **kwargs)
            duration = time.time() - start_time
            result_summary = _get_result_summary(result)
            agent_logger.info(f"✓ {class_name}.{method_name}() completed in {duration:.2f}s")
            agent_logger.debug(f"  Result: {result_summary}")
            return result
        except Exception as e:
            duration = time.time() - start_time
            agent_logger.error(
                f"✗ {class_name}.{method_name}() failed after {duration:.2f}s: {e}",
                exc_info=True,
                extra={
                    'agent_class': class_name,
                    'method': method_name,
                    'error_type': type(e).__name__,
                    'duration': duration
                }
            )
            raise

    # Return appropriate wrapper based on whether function is async
    if inspect.iscoroutinefunction(func):
        return async_wrapper
    else:
        return sync_wrapper


def _format_params(params: dict[str, Any], max_length: int = 200) -> str:
    """
    Format parameters for logging, truncating long values and sanitizing sensitive data.

    Args:
        params: Dictionary of parameter names to values
        max_length: Maximum length for string representations

    Returns:
        Formatted string representation of parameters
    """
    formatted = {}
    sensitive_keys = {'password', 'token', 'api_key', 'secret', 'key', 'auth'}

    for key, value in params.items():
        # Check for sensitive keys
        if any(sk in key.lower() for sk in sensitive_keys):
            formatted[key] = "***REDACTED***"
            continue

        # Get string representation
        value_str = _safe_repr(value)

        # Truncate if too long
        if len(value_str) > max_length:
            formatted[key] = value_str[:max_length] + f"... ({len(value_str)} total chars)"
        else:
            formatted[key] = value_str

    return str(formatted)


def _safe_repr(obj: Any, max_depth: int = 3) -> str:
    """
    Safely get string representation of an object, handling complex types.

    Args:
        obj: Object to represent
        max_depth: Maximum depth for nested structures

    Returns:
        String representation
    """
    try:
        # Handle common types explicitly
        if obj is None:
            return "None"
        elif isinstance(obj, (str, int, float, bool)):
            return repr(obj)
        elif isinstance(obj, dict):
            if max_depth <= 0:
                return f"{{...{len(obj)} items...}}"
            items = [f"{k}: {_safe_repr(v, max_depth-1)}" for k, v in list(obj.items())[:3]]
            suffix = f", ...{len(obj)-3} more" if len(obj) > 3 else ""
            return "{" + ", ".join(items) + suffix + "}"
        elif isinstance(obj, (list, tuple)):
            if max_depth <= 0:
                return f"[...{len(obj)} items...]"
            items = [_safe_repr(item, max_depth-1) for item in obj[:3]]
            suffix = f", ...{len(obj)-3} more" if len(obj) > 3 else ""
            return f"[{', '.join(items)}{suffix}]"
        elif hasattr(obj, '__class__'):
            # For custom objects, show class name and key attributes
            class_name = obj.__class__.__name__

            # Try to get a meaningful summary
            if hasattr(obj, '__dict__'):
                attrs = list(obj.__dict__.keys())[:3]
                return f"<{class_name} with {len(obj.__dict__)} attrs: {attrs}>"
            else:
                return f"<{class_name} object>"
        else:
            return str(obj)
    except Exception as e:
        return f"<repr failed: {type(obj).__name__}>"


def _get_result_summary(result: Any) -> str:
    """
    Get a concise summary of the result for logging.

    Args:
        result: The result object to summarize

    Returns:
        String summary of the result
    """
    try:
        # Handle AgentPrediction objects
        if hasattr(result, 'success') and hasattr(result, 'summary'):
            success = getattr(result, 'success', None)
            summary = getattr(result, 'summary', '')
            error = getattr(result, 'error', None)

            parts = [f"success={success}"]
            if summary:
                summary_truncated = summary[:100] + "..." if len(summary) > 100 else summary
                parts.append(f"summary='{summary_truncated}'")
            if error:
                parts.append(f"error='{str(error)[:50]}'")

            return ", ".join(parts)

        # Handle dspy.Prediction objects
        elif hasattr(result, '_store'):
            store_keys = list(result._store.keys())[:5]
            return f"Prediction with keys: {store_keys}"

        # Handle dictionaries
        elif isinstance(result, dict):
            keys = list(result.keys())[:5]
            suffix = f", ...{len(result)-5} more" if len(result) > 5 else ""
            return f"dict with {len(result)} keys: {keys}{suffix}"

        # Handle strings
        elif isinstance(result, str):
            return f"'{result[:100]}...'" if len(result) > 100 else f"'{result}'"

        # Handle lists/tuples
        elif isinstance(result, (list, tuple)):
            return f"{type(result).__name__} with {len(result)} items"

        # Default: show type
        else:
            return f"{type(result).__name__}"

    except Exception as e:
        return f"<summary failed: {type(result).__name__}>"


def create_agent_logger(agent_class: type) -> logging.Logger:
    """
    Create a properly namespaced logger for an agent class.

    Args:
        agent_class: The agent class to create a logger for

    Returns:
        Configured logger instance
    """
    logger_name = f"{agent_class.__module__}.{agent_class.__name__}"
    return logging.getLogger(logger_name)
