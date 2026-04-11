import logging

import mlflow

from src.app_config.environment import ENABLE_TRACING

logger = logging.getLogger(__name__)


def set_trace_tags(**kwargs) -> None:
    """Sets trace id and tags to the current trace."""
    if not ENABLE_TRACING:
        return

    trace_id = mlflow.get_active_trace_id() or mlflow.get_last_active_trace_id()
    if not trace_id:
        logger.warning(
            f"No trace id found when setting trace tags with kwargs: {kwargs}"
        )
        return

    for key, value in kwargs.items():
        try:
            mlflow.set_trace_tag(trace_id, key, str(value))
        except Exception as exc:
            # With MLflow async logging enabled (the default for this demo)
            # the trace row is still in the client-side buffer when
            # conclude_stream() fires — tagging races the flush and hits
            # `FOREIGN KEY constraint failed` on trace_tags. The tags are
            # non-critical (just user/session metadata), so log and move on
            # instead of crashing the SSE stream with a 500.
            logger.warning(
                "Failed to set MLflow trace tag %s=%s on trace %s: %s",
                key,
                value,
                trace_id,
                exc,
            )
