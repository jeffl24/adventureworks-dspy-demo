import datetime
import json
import logging
from typing import Any, AsyncIterable, Optional

import dspy

from dspy.streaming import StreamResponse, StatusMessage

from sqlmodel.ext.asyncio.session import AsyncSession

from src.agents.status_messages import ToolCall, ToolCallResult, ToolCallError
from src.api.request_models import StreamingPayload, User
from src.db import add_token_usage
from src.db.user_session.chat_history import add_chat_history
from src.db.user_session.model import ChatItemMetadata, UserSession, PlanningSession
from src.db.user_session.postgres import (
    save_user_session,
    select_user_session_metadata,
    update_chat_items_metadata_for_session,
)
from src.app_config.environment import (
    QUERY_HANDLING_LLM_MODEL_ID,
    QUERY_HANDLING_MODEL_TEMPERATURE,
    QUERY_HANDLING_MAX_TOKEN_COUNT,
)
from src.agents.agent_base.agent import DSPyAgentBase
from src.utilities.tracing import set_trace_tags
from src.utilities.request_token_tracker import (
    get_request_token_totals,
    create_request_token_tracker,
)

logger = logging.getLogger(__name__)


def summarize_user_input(user_input: str) -> str:
    class Summarizer(dspy.Signature):
        """Summarize user input into a brief, descriptive title for chat session identification."""

        input: str = dspy.InputField(desc="User input to summarize")
        summary: str = dspy.OutputField(desc="Brief summary for session title")

    lm = dspy.LM(
        model=QUERY_HANDLING_LLM_MODEL_ID,
        max_tokens=QUERY_HANDLING_MAX_TOKEN_COUNT,
        temperature=QUERY_HANDLING_MODEL_TEMPERATURE,
    )
    with dspy.context(lm=lm, track_usage=True):
        # Use DSPy Predict module with the global configuration
        summarize = dspy.Predict(Summarizer)
        result = summarize(input=user_input)

    return result.summary


async def create_new_user_session(
    username: str,
    session_id: str,
    summary_title: str,
    chat_items_metadata: list,
    session: AsyncSession,
) -> None:
    user_session = UserSession(
        username=username,
        session_id=session_id,
        date_created=datetime.datetime.now(),
        last_date_updated=datetime.datetime.now(),
        summary_title=summary_title,
        is_deleted=False,
        chat_items_metadata=chat_items_metadata,
    )
    await save_user_session(user_session, session)


async def conclude_stream(
    username: str,
    session_id: str,
    user_input: str,
    total_tokens: int,
    db_session: AsyncSession,
    sources: list[dict] = [],
    queries: list[str] = [],
    requests: list[dict] = [],
    planning_session: Optional[PlanningSession] = None,
) -> None:
    # check if user session already exists in the database, don't want to overwrite if it's already there
    user_session = await select_user_session_metadata(username, session_id, db_session)
    new_chat_item_metadata = ChatItemMetadata(
        question_tokens=total_tokens,
        sources=sources,
        queries=queries,
        requests=requests,
        planning_session=planning_session,
    )

    if not user_session:
        # at this point, the input will always be the first question/prompt in the session
        # TODO: this is returning just the summary.
        # We should return the entire predict object to get token usage from it
        message_summary = summarize_user_input(user_input)
        set_trace_tags(user=username, session=session_id)

        await create_new_user_session(
            username,
            session_id,
            message_summary,
            [new_chat_item_metadata.model_dump()],
            db_session,
        )
    else:
        chat_items_metadata = user_session.chat_items_metadata
        chat_items_metadata.append(new_chat_item_metadata.model_dump())

        await update_chat_items_metadata_for_session(
            username, session_id, chat_items_metadata, db_session
        )


def collect_token_usage():
    # Extract token usage from request-scoped tracker
    usage = get_request_token_totals()
    logger.info(f"Token usage from request tracker: {usage}")
    return usage


def final_event_data(final_event: str, final_message_data: dict) -> dict:
    return {"event": final_event, "data": json.dumps(final_message_data)}


async def save_session_history(response: str, session_id: str, user_input: str, db_session: AsyncSession) -> None:
    """Save session history to PostgreSQL"""
    try:
        await add_chat_history(session_id, user_input, response, db_session)
    except Exception as e:
        logger.error(f"Failed to save session history: {e}")


class DataCollector:
    def __init__(self) -> None:
        self.tool_calls: list[ToolCall] = []
        self.tool_results: list[ToolCallResult] = []
        self.data: list[str] = []

    def add_tool_call(self, tool_call: ToolCall) -> None:
        self.tool_calls.append(tool_call)

    def add_tool_result(self, tool_result: ToolCallResult) -> None:
        self.tool_results.append(tool_result)

    def populate_data_map(
        self, agent: DSPyAgentBase, data_map: dict[str, list[str | dict]]
    ) -> dict[str, list[str | dict[str, Any]]]:
        for tool_call in self.tool_calls:
            if key := agent.map_datum(tool_call.tool_name):
                data_map[key].append(tool_call.tool_args)
        for tool_result in self.tool_results:
            if tool_result.sources:
                data_map["sources"].extend(tool_result.sources)
        for k, v in data_map.items():
            data_map[k] = self.ensure_unique(v)
        return data_map

    @staticmethod
    def ensure_unique(data: list[str | dict]) -> list[str | dict]:
        try:
            unique_list = list(set(data))
        except TypeError as e:
            if "unhashable type: 'dict'" not in str(e):
                raise e
            unique_list = []
            seen = set()

            for d in data:
                # Convert dictionary items to a frozenset to make it hashable for the set 'seen'
                frozen_dict = frozenset(d.items())  # type: ignore
                if frozen_dict not in seen:
                    seen.add(frozen_dict)
                    unique_list.append(d)

        return unique_list


_data_collector: DataCollector | None = None


def get_data_collector() -> DataCollector:
    global _data_collector
    if _data_collector is None:
        _data_collector = DataCollector()
    return _data_collector


def close_data_collector() -> None:
    global _data_collector
    _data_collector = None


async def process_chunk(
    chunk, session_id: str, verbose: bool, result_accessor: str = "answer"
) -> tuple[dict, str | dspy.Prediction]:
    """
    Process a chunk of the streamified agent.

    Args:
        chunk: The chunk to process
        session_id: The session ID
        verbose: Whether to include verbose output
        result_accessor: Name of the results output field on the final DSPy Prediction object

    Returns:
        tuple[dict, str]
            chunk_data: The chunk data to yield to the frontend client
            agent_output: Full agent output(regardless of verbose setting) to store in session history
    """
    if isinstance(chunk, StreamResponse):
        agent_output = chunk.chunk
        response_data = {
            "answer": agent_output,
            "session_id": session_id,
        }
        chunk_data = {
            "data": json.dumps(response_data),
            "event": "data",
        }
    elif isinstance(chunk, StatusMessage):
        # NOTE: still not sure if we should be storing tool call results in session history. I think we should but not sure.
        message = chunk.message

        # Handle planning and agent progress events
        # These are internal status messages that should be passed through to the frontend
        # but NOT accumulated into the response text
        planning_event_types = [
            "planning_start",
            "agent_selected",
            "agent_completed",
            "planning_complete",
        ]
        # Chart generation events are internal progress indicators
        chart_event_types = [
            "chart_generation_start",
            "chart_generation_complete",
            "chart_generation_error",
        ]

        if isinstance(message, dict) and message.get("type") in planning_event_types:
            agent_output = message.get("answer", "")
            response_data = message  # Pass through the entire progress event
        elif isinstance(message, dict) and message.get("type") in chart_event_types:
            # Chart events are progress indicators - don't include in response text
            agent_output = ""  # Don't accumulate into response
            response_data = message  # Pass through for frontend handling
        elif isinstance(message, ToolCall):
            data_collector = get_data_collector()
            data_collector.add_tool_call(message)
            agent_output = f"Calling tool: {message.tool_name}"
            response_data = {
                "session_id": session_id,
                "tool_name": message.tool_name,
            }
            if verbose:
                response_data["answer"] = message.verbose_tool_call
        elif isinstance(message, ToolCallResult):
            if message.sources:
                data_collector = get_data_collector()
                data_collector.add_tool_result(message)
            agent_output = message.tool_result
            answer = message.tool_result if verbose else ""
            response_data = {
                "answer": answer,
                "tool_completed": True,
                "session_id": session_id,
            }
        elif isinstance(message, ToolCallError):
            answer = "There was an error calling the tool. "
            agent_output = answer + message.error_message
            response_data = {
                "answer": agent_output if verbose else answer,
                "tool_completed": True,
                "session_id": session_id,
            }
        else:
            # Default handling for unknown status message types
            agent_output = str(message)
            response_data = {
                "answer": agent_output,
                "session_id": session_id,
            }
        chunk_data = {
            "data": json.dumps(response_data),
            "event": "data",
        }
    elif isinstance(chunk, dspy.Prediction):
        logger.info("Received final prediction from streamified agent")
        agent_output = chunk
        # Send completion signal
        response_data = {
            "answer": getattr(chunk, result_accessor),
            "session_id": session_id,
        }
        chunk_data = {
            "data": json.dumps(response_data),
            "event": "data",
        }
    else:
        logger.debug(f"Received other chunk type: {type(chunk)}")
        return dict(), str()

    return chunk_data, agent_output


def unpack_streaming_payload(
    streaming_payload: StreamingPayload,
) -> tuple[int, str, str, bool, str, User]:
    token_usage = streaming_payload.current_token_usage
    user_input = (
        streaming_payload.reformulated_user_input or streaming_payload.user_input.input
    )
    original_user_input = streaming_payload.original_user_input
    verbose = streaming_payload.config.configurable.get("verbose_output", True)
    session_id = streaming_payload.config.configurable["session_id"]
    user: User = streaming_payload.user
    return token_usage, user_input, original_user_input, verbose, session_id, user


async def agent_stream(
    streaming_payload: StreamingPayload,
    db_session: AsyncSession,
    agent: DSPyAgentBase,
    **predictor_kwargs,
) -> AsyncIterable[dict]:
    """Separate stream generator function to reduce nesting complexity."""
    close_data_collector()

    # Initialize request-scoped token tracker
    create_request_token_tracker()
    logger.debug("Created request token tracker for agent stream")

    streamified_agent = await agent.streamify()

    # Unpack streaming_payload parameters
    (
        token_usage,
        reformulated_user_input,
        original_user_input,
        verbose,
        session_id,
        user,
    ) = unpack_streaming_payload(streaming_payload)
    data_map = {"sources": [], "queries": [], "requests": []}
    response = ""
    final_agent_output = None  # Track final agent output for planning session

    logger.info(f"Starting _stream for user: {user.username}, session: {session_id}")

    try:
        async for chunk in streamified_agent(question=reformulated_user_input, **predictor_kwargs):  # type: ignore
            chunk_data, agent_output = await process_chunk(
                chunk=chunk,
                session_id=session_id,
                verbose=verbose,
                result_accessor=agent.result_accessor,
            )

            # Capture final agent output (dspy.Prediction) for planning session data
            if isinstance(chunk, dspy.Prediction):
                final_agent_output = chunk

            if isinstance(agent_output, dspy.Prediction):
                agent_output = getattr(agent_output, agent.result_accessor, None)

            # Only accumulate non-planning progress messages for session history
            if agent_output:
                # Skip all planning status messages - let predictions provide the user message
                if isinstance(chunk, StatusMessage) and isinstance(chunk.message, dict):
                    message = chunk.message
                    # Skip all planning-related status messages
                    if message.get("type") not in [
                        "planning_start",
                        "agent_selected",
                        "agent_completed",
                        "planning_complete",
                    ]:
                        response += agent_output
                elif not isinstance(chunk, StatusMessage):
                    # Include regular streaming responses and predictions
                    response += agent_output

            if chunk_data:
                yield chunk_data

        # Set trace tags, handling agents that may not have trace_data
        trace_kwargs = {"user": user.username, "session": session_id}
        try:
            trace_kwargs.update(agent.trace_data)
        except (AttributeError, TypeError):
            # Agent doesn't have trace_data or it's not accessible
            pass
        set_trace_tags(**trace_kwargs)

        usage = collect_token_usage()

        logger.info("Agent streaming completed.")

        # Add the user input and entire response of the agent to the PostgreSQL chat history
        logger.debug("Saving session history")
        await save_session_history(response, session_id, original_user_input, db_session)

        try:
            logger.debug("Adding token usage to database")
            updated_usage = await add_token_usage(
                session=db_session,
                user=user,
                tokens=usage.get("total_tokens", 0),
                input_tokens=usage.get("prompt_tokens", 0),
                output_tokens=usage.get("completion_tokens", 0),
            )
            logger.info(f"Updated token usage: {updated_usage}")
        except Exception as e:
            logger.exception(f"Unable to record token usage: {e}")

    except Exception as e:
        logger.exception(f"Exception encountered in streaming generator: \n {e}")
        final_event = "error"
        final_message_data = {
            "status_code": 500,
            "message": str(e) if str(e) else "Internal Server Error",
        }
        updated_usage = None
        usage = collect_token_usage()  # Ensure usage is defined for finally block
        
        # Yield error event immediately before entering finally block
        try:
            error_data = {
                "status_code": 500,
                "message": str(e) if str(e) else "Internal Server Error",
            }
            yield {"event": "error", "data": json.dumps(error_data)}
        except Exception as yield_error:
            logger.exception(f"Failed to yield error event: {yield_error}")
    else:
        logger.info("Stream completed successfully")
        final_event = "end"
        final_message_data = {}
    finally:
        try:
            data_collector = get_data_collector()
            data_map = data_collector.populate_data_map(agent=agent, data_map=data_map)

            # Get planning session directly from final agent output
            planning_session = None
            if final_agent_output and hasattr(final_agent_output, "planning_session"):
                planning_session_data = getattr(
                    final_agent_output, "planning_session", None
                )
                if planning_session_data:
                    try:
                        planning_session = PlanningSession(**planning_session_data)
                        logger.debug(
                            f"Using planning session from agent output for persistence: {planning_session.session_id}"
                        )
                    except Exception as e:
                        logger.warning(
                            f"Failed to extract planning session from agent output: {e}"
                        )

            logger.debug("Concluding stream")
            await conclude_stream(
                username=user.username,
                session_id=session_id,
                user_input=reformulated_user_input,
                total_tokens=usage.get("total_tokens", 0),
                db_session=db_session,
                sources=data_map["sources"],  # type: ignore
                queries=data_map["queries"],  # type: ignore
                requests=data_map["requests"],  # type: ignore
                planning_session=planning_session,
            )

            final_message_data.update(
                {
                    "question_tokens": usage.get("prompt_tokens", 0),
                    "month_to_date": updated_usage if updated_usage else token_usage,
                    "quota": user.role.token_quota,
                }
            )
            final_message_data.update({k: v for k, v in data_map.items() if v})

            logger.info(f"Yielding final event: {final_event}")
            yield final_event_data(final_event, final_message_data)
        except Exception as finally_error:
            logger.exception(f"Exception in finally block: {finally_error}")
            # Last resort: yield a minimal error event if we haven't already
            if final_event != "error":
                try:
                    yield {"event": "error", "data": json.dumps({
                        "status_code": 500,
                        "message": "Stream processing failed"
                    })}
                except Exception:
                    pass  # If we can't even yield, give up
