"""
SSE client for the AdventureWorks agent API.

Sends questions to /private/rag/stream, parses SSE events,
and returns structured results including agent answers, SQL queries,
planning steps, and routing decisions.
"""

import json
import time
import uuid
import logging
import requests

logger = logging.getLogger(__name__)

API_BASE = "http://localhost:8000"
RAG_ENDPOINT = f"{API_BASE}/private/rag/stream"


def send_question(
    question: str, timeout: int = 120, max_retries: int = 3, retry_delay: int = 15
) -> dict:
    """
    Send a question to the agent API and parse the SSE response.
    Retries on 503/UNAVAILABLE errors with exponential backoff.

    Returns:
        Dict with keys:
        - answer: str (final agent answer)
        - agent_name: str (which agent was used)
        - sql_query: str | None (if SQL agent was used)
        - query_results: list | None (raw SQL results)
        - planning_steps: list (all planning steps)
        - success: bool
        - error: str | None
        - latency_seconds: float
        - raw_events: list (all SSE events)
    """
    session_id = str(uuid.uuid4())
    payload = {
        "input": {"input": question},
        "config": {
            "configurable": {"session_id": session_id, "verbose_output": True},
            "callbacks": [],
            "metadata": {},
        },
    }

    result = {
        "answer": "",
        "agent_name": None,
        "sql_query": None,
        "query_results": None,
        "planning_steps": [],
        "success": False,
        "error": None,
        "latency_seconds": 0.0,
        "raw_events": [],
        "detailed_results": None,
    }

    start = time.time()
    try:
        resp = requests.post(
            RAG_ENDPOINT,
            json=payload,
            headers={"Content-Type": "application/json"},
            stream=True,
            timeout=timeout,
        )
        resp.raise_for_status()

        current_event = "data"
        current_data_lines = []

        for line in resp.iter_lines(decode_unicode=True):
            if line is None:
                continue

            line_str = line if isinstance(line, str) else line.decode("utf-8")

            if line_str.startswith("event:"):
                current_event = line_str[len("event:"):].strip()
                continue

            if line_str.startswith("data:"):
                data_str = line_str[len("data:"):].strip()
                try:
                    data = json.loads(data_str)
                except json.JSONDecodeError:
                    continue

                result["raw_events"].append(
                    {"event": current_event, "data": data}
                )

                if current_event == "end":
                    result["success"] = True
                    continue

                if current_event == "error":
                    result["error"] = data.get("message", str(data))
                    continue

                evt_type = data.get("type", "")

                if evt_type == "agent_selected":
                    if result["agent_name"] is None:
                        result["agent_name"] = data.get("agent_name")

                elif evt_type == "agent_completed":
                    agent = data.get("agent_name", "")
                    step = {
                        "agent_name": agent,
                        "success": data.get("success", False),
                        "results_summary": data.get("results_summary", ""),
                        "agent_answer": data.get("agent_answer", ""),
                        "step_number": data.get("step_number"),
                    }
                    result["planning_steps"].append(step)

                    detailed = data.get("detailed_results", {})
                    if detailed:
                        result["detailed_results"] = detailed

                    if agent == "sql" and detailed:
                        result["sql_query"] = detailed.get("sql_query")
                        result["query_results"] = detailed.get("query_results")

                    if data.get("agent_answer"):
                        result["answer"] = data["agent_answer"]

                elif evt_type == "planning_complete":
                    session = data.get("planning_session", {})
                    if session.get("status") == "completed":
                        result["success"] = True

                elif not evt_type and "answer" in data:
                    if data["answer"] and not data["answer"].startswith("\ud83e\udd14"):
                        result["answer"] = data["answer"]

                current_event = "data"

            elif line_str.strip() == "":
                current_event = "data"

    except requests.exceptions.Timeout:
        result["error"] = f"Request timed out after {timeout}s"
    except requests.exceptions.ConnectionError:
        result["error"] = "Could not connect to API at " + API_BASE
    except Exception as e:
        result["error"] = str(e)

    result["latency_seconds"] = round(time.time() - start, 2)

    if not result["answer"] and result["planning_steps"]:
        for step in reversed(result["planning_steps"]):
            if step.get("agent_answer"):
                result["answer"] = step["agent_answer"]
                break

    # Retry on upstream model 503 errors
    is_503 = (
        "UNAVAILABLE" in (result.get("error") or "")
        or "UNAVAILABLE" in result.get("answer", "")
        or "encountered an error" in result.get("answer", "").lower()
    )
    if is_503 and max_retries > 0:
        delay = retry_delay
        logger.warning(
            "Upstream 503 for '%s', retrying in %ds (%d left)",
            question[:50], delay, max_retries,
        )
        time.sleep(delay)
        return send_question(
            question, timeout=timeout,
            max_retries=max_retries - 1,
            retry_delay=retry_delay * 2,
        )

    return result
