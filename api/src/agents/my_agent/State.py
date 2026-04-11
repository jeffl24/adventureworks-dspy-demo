from typing import List, Any, Annotated, Dict, Optional
from typing_extensions import TypedDict
import operator


class AgentState(TypedDict, total=False):
    """Unified state for the SQL agent workflow."""

    # Input
    question: str

    # Tag Resolution
    resolved_tags: List[Dict[str, Any]]  # List of {original, tag_path, human_name, score}
    enriched_question: str  # Question with tag context for LLM

    # Intermediate states
    parsed_question: Dict[str, Any]
    unique_nouns: List[str]
    sql_query: str
    sql_valid: bool
    sql_issues: str
    results: List[Any]
    column_names: List[str]  # Column headers from SQL query
    error: str

    # Output
    answer: str
    visualization: str
    visualization_reason: str
    formatted_data_for_visualization: Dict[str, Any]
