import json
import logging
import asyncio
from typing import AsyncGenerator

from fastapi import Depends, HTTPException, Request
from sse_starlette.sse import EventSourceResponse
from pydantic import BaseModel, Field

from src.utilities.jwt import verify_token

logger = logging.getLogger(__name__)


class SqlAgentInput(BaseModel):
    input: str = Field(..., description="The user's natural language query")


class SqlAgentConfig(BaseModel):
    session_id: str = Field(default="", description="Session ID for conversation tracking")


class SqlAgentRequest(BaseModel):
    input: SqlAgentInput
    config: SqlAgentConfig = Field(default_factory=SqlAgentConfig)


class SqlAgentNodeOutput(BaseModel):
    """Output from a single node in the SQL agent workflow."""
    node_name: str
    status: str  # "started", "completed", "error"
    message: str = ""
    data: dict = Field(default_factory=dict)


async def run_sql_agent_streaming(question: str) -> AsyncGenerator[dict, None]:
    """
    Run the SQL agent workflow and yield SSE events for each node.
    Yields dicts that sse-starlette will format as SSE events.
    """
    import sys
    import os
    
    # Add the agents directory to path for module resolution
    agents_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "agents", "my_agent")
    if agents_path not in sys.path:
        sys.path.insert(0, os.path.dirname(agents_path))
    
    from my_agent.WorkflowManager import WorkflowManager
    
    workflow_manager = WorkflowManager()
    app = workflow_manager.create_workflow().compile()
    
    # Define node descriptions for user-friendly messages
    node_descriptions = {
        "resolve_tags": "Resolving tag names to database paths...",
        "parse_question": "Parsing your question...",
        "get_unique_nouns": "Identifying key entities...",
        "generate_sql": "Generating SQL query...",
        "validate_and_fix_sql": "Validating SQL query...",
        "execute_sql": "Executing query on database...",
        "format_results": "Formatting results...",
        "choose_visualization": "Choosing best visualization...",
        "format_data_for_visualization": "Preparing visualization data...",
    }
    
    try:
        # Use stream mode to get node-by-node updates
        current_state = {"question": question}
        
        for event in app.stream(current_state, stream_mode="updates"):
            for node_name, node_output in event.items():
                # Send node started event
                started_event = {
                    "type": "node_started",
                    "node_name": node_name,
                    "message": node_descriptions.get(node_name, f"Processing {node_name}..."),
                }
                yield {"event": "data", "data": json.dumps(started_event)}
                
                # Small delay for UI feedback
                await asyncio.sleep(0.1)
                
                # Send node completed event with relevant data
                completed_event = {
                    "type": "node_completed",
                    "node_name": node_name,
                    "status": "success",
                    "data": {},
                }
                
                # Include relevant output based on node
                if node_name == "resolve_tags" and "resolved_tags" in node_output:
                    completed_event["data"]["resolved_tags"] = node_output.get("resolved_tags", [])
                elif node_name == "parse_question" and "parsed_question" in node_output:
                    completed_event["data"]["parsed_question"] = node_output.get("parsed_question", {})
                elif node_name == "generate_sql" and "sql_query" in node_output:
                    completed_event["data"]["sql_query"] = node_output.get("sql_query", "")
                elif node_name == "execute_sql" and "results" in node_output:
                    # Don't send full results, just a summary
                    results = node_output.get("results", [])
                    completed_event["data"]["row_count"] = len(results) if results else 0
                elif node_name == "format_results" and "answer" in node_output:
                    completed_event["data"]["answer"] = node_output.get("answer", "")
                elif node_name == "choose_visualization":
                    completed_event["data"]["visualization"] = node_output.get("visualization", "")
                    completed_event["data"]["visualization_reason"] = node_output.get("visualization_reason", "")
                elif node_name == "format_data_for_visualization":
                    completed_event["data"]["formatted_data_for_visualization"] = node_output.get(
                        "formatted_data_for_visualization", {}
                    )
                
                # Update current state with node output
                current_state.update(node_output)
                
                yield {"event": "data", "data": json.dumps(completed_event)}
        
        # Send final result
        final_event = {
            "type": "final_result",
            "answer": current_state.get("answer", ""),
            "visualization": current_state.get("visualization", ""),
            "visualization_reason": current_state.get("visualization_reason", ""),
            "formatted_data_for_visualization": current_state.get("formatted_data_for_visualization", {}),
        }
        yield {"event": "data", "data": json.dumps(final_event)}
        
    except Exception as e:
        logger.error(f"Error in SQL agent workflow: {e}", exc_info=True)
        error_event = {
            "type": "error",
            "message": str(e),
            "status_code": 500,
        }
        yield {"event": "error", "data": json.dumps(error_event)}
    
    # Send end event
    end_event = {"type": "end"}
    yield {"event": "end", "data": json.dumps(end_event)}


async def sql_agent_stream_endpoint(
    request: Request,
    payload: SqlAgentRequest,
) -> EventSourceResponse:
    """
    Stream SQL agent workflow results via Server-Sent Events.
    
    The workflow processes the user's query through multiple nodes:
    1. resolve_tags - Maps human-readable names to database paths
    2. parse_question - Parses the natural language question
    3. get_unique_nouns - Extracts key entities
    4. generate_sql - Generates SQL query
    5. validate_and_fix_sql - Validates and fixes the query
    6. execute_sql - Runs the query
    7. format_results - Formats the answer
    8. choose_visualization - Selects appropriate chart type
    9. format_data_for_visualization - Prepares chart data
    
    Each node sends SSE events for real-time progress updates.
    """
    try:
        username = request.state.claims.get("username", "anonymous")
        logger.info(f"SQL Agent query from {username}: {payload.input.input[:100]}...")
        
        question = payload.input.input
        if not question.strip():
            raise HTTPException(status_code=400, detail="Query cannot be empty")
        
        return EventSourceResponse(
            run_sql_agent_streaming(question),
            media_type="text/event-stream",
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to process SQL agent query: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error")

