"""
LLM Commentary Generation Module for Water Treatment Plant Reports

This module provides DSPy-based commentary generation for report sections,
integrating with the existing config-driven report system.
"""

import logging
from typing import Dict, List, Optional, Any
import dspy
from dataclasses import dataclass

from src.app_config.environment import COMMENTARY_LLM_MODEL_ID

logger = logging.getLogger(__name__)


class ChartAnalysisSignature(dspy.Signature):
    """Analyze individual chart to extract key insights for water treatment plant operations.

    You are an expert water treatment plant operations analyst specializing in reverse osmosis (RO) systems.

    DOMAIN KNOWLEDGE:
    - RO Systems: Reverse osmosis trains (A, B, C, etc) process water through high-pressure membranes
    - CIP (Clean-in-Place): Regular membrane cleaning cycles essential for maintaining performance
    - Key Performance Indicators: Permeate flow rate, recovery rate, salt passage, pressure differentials
    - Downtime Classification: Maintenance (planned CIP), equipment failures, operational issues
    - Performance Metrics: Production targets, quality parameters, energy consumption
    - Operational Context: 24/7 operations, regulatory compliance, cost optimization

    DATA CONTEXT:
    - Do not flag missing data past the stated coverage period
    - When evaluating production targets, consider the completeness of the data before assuming we missed the target
    - Frame findings relative to available period

    ANALYSIS FOCUS:
    - Extract 2-3 KEY DATA POINTS from the chart
    - Identify TRENDS, PATTERNS, or ANOMALIES
    - Note TARGET ACHIEVEMENTS or DEVIATIONS
    - Focus on OPERATIONAL STATUS and PERFORMANCE

    OUTPUT REQUIREMENTS:
    - Factual observations only
    - No explanations or recommendations
    - Structured bullet points preferred
    """

    # Inputs
    chart_description: str = dspy.InputField(
        desc="Detailed text description of chart configuration and data"
    )
    chart_image: Optional[dspy.Image] = dspy.InputField(
        desc="Chart image for visual analysis"
    )
    analysis_focus: str = dspy.InputField(desc="Specific aspects to focus analysis on")
    data_completeness: str = dspy.InputField(
        desc="Data coverage: e.g., 'Through Sept 15 (15 of 30 days)'"
    )

    # Output
    chart_insights: str = dspy.OutputField(
        desc="Key factual insights extracted from chart analysis in structured format"
    )


class ContentSynthesisSignature(dspy.Signature):
    """Synthesize multiple content insights into brief, unified water treatment plant commentary.

    You are an expert water treatment plant operations analyst specializing in reverse osmosis (RO) systems.

    DOMAIN KNOWLEDGE:
    - RO Systems: Reverse osmosis trains (A, B, C, etc) process water through high-pressure membranes
    - CIP (Clean-in-Place): Regular membrane cleaning cycles essential for maintaining performance
    - Key Performance Indicators: Permeate flow rate, recovery rate, salt passage, pressure differentials
    - Downtime Classification: Maintenance (planned CIP), equipment failures, operational issues
    - Performance Metrics: Production targets, quality parameters, energy consumption
    - Operational Context: 24/7 operations, regulatory compliance, cost optimization

    DATA CONTEXT:
    - Do not flag missing data past the stated coverage period
    - When evaluating production targets, consider the completeness of the data before assuming we missed the target
    - Frame findings relative to available period

    SYNTHESIS REQUIREMENTS:
    - Synthesize ALL provided insights into UNIFIED commentary
    - Write EXACTLY 1-2 SHORT sentences maximum
    - State MOST SIGNIFICANT findings only
    - Focus on OVERALL STATUS across all content
    - The customer will see this report and it is a big deal. Do not be alarmist or unprofessional.

    EXAMPLES OF DESIRED STYLE:
    - "Production targets were consistently met across both RO trains with stable permeate quality throughout the month."
    - "System availability maintained 95% uptime with differential pressures within normal operating ranges."
    - "Recovery rates exceeded 60% target across both trains while maintaining acceptable power consumption levels."

    AVOID THESE VERBOSE PATTERNS:
    - Do NOT explain why something happened or opine on what may have caused a performance hit
    - Do NOT suggest what should be done
    - Do NOT use phrases like "indicating," "suggesting," "warranting investigation"
    - Do NOT provide context about equipment issues or disruptions unless directly asked
    - Do NOT repeat individual findings - synthesize them
    """

    # Inputs
    chart_insights: List[str] = dspy.InputField(
        desc="Key insights extracted from individual chart analyses"
    )
    table_content: List[str] = dspy.InputField(desc="Processed table content and data")
    commentary_content: List[str] = dspy.InputField(
        desc="Previous commentary content being referenced"
    )
    analysis_prompt: str = dspy.InputField(
        desc="Specific analysis instructions and focus areas"
    )
    data_completeness: str = dspy.InputField(
        desc="Data coverage: e.g., 'Through Sept 15 (15 of 30 days)'"
    )

    # Output
    commentary: str = dspy.OutputField(
        desc="Brief unified commentary in exactly 1-3 short sentences maximum synthesizing all provided content"
    )


class CommentaryGenerator(dspy.Module):
    """Unified two-stage commentary generator for water treatment plant reports."""

    def __init__(self):
        super().__init__()
        self.chart_analyzer = dspy.ChainOfThought(ChartAnalysisSignature)
        self.content_synthesizer = dspy.ChainOfThought(ContentSynthesisSignature)

    def analyze_chart(
        self,
        chart_description: str,
        chart_image_path: Optional[str],
        analysis_focus: str,
        data_completeness: str,
    ) -> str:
        """
        Stage 1: Analyze individual chart to extract key insights.

        Args:
            chart_description: Detailed text description of chart
            chart_image_path: Optional path to chart image
            analysis_focus: Specific aspects to focus on
            data_completeness: Data coverage description

        Returns:
            Chart insights as text
        """
        try:
            # Load image if path provided
            chart_image = None
            if chart_image_path:
                try:
                    chart_image = dspy.Image.from_file(chart_image_path)
                except Exception as e:
                    logger.error(f"Failed to load image from {chart_image_path}: {e}")
                    chart_image = None

            # Use DSPy context pattern for thread-safe token tracking
            lm = dspy.LM(
                model=COMMENTARY_LLM_MODEL_ID,
                max_tokens=2048,
                temperature=0.3,
            )
            with dspy.context(lm=lm, track_usage=True):
                result = self.chart_analyzer(
                    chart_description=chart_description,
                    chart_image=chart_image,
                    analysis_focus=analysis_focus,
                    data_completeness=data_completeness,
                )

            return getattr(result, "chart_insights", "")

        except Exception as e:
            logger.error(f"Error analyzing chart: {e}")
            return ""

    def generate_unified_commentary(
        self,
        chart_insights: List[str],
        table_content: List[str],
        commentary_content: List[str],
        analysis_prompt: str,
        data_completeness: str,
    ) -> str:
        """
        Stage 2: Synthesize all content insights into unified commentary.

        Args:
            chart_insights: Insights from individual chart analyses
            table_content: Processed table content
            commentary_content: Previous commentary content
            analysis_prompt: Specific analysis instructions
            data_completeness: Data coverage description

        Returns:
            Unified commentary text
        """
        try:
            # Use DSPy context pattern for thread-safe token tracking
            lm = dspy.LM(
                model=COMMENTARY_LLM_MODEL_ID,
                max_tokens=2048,
                temperature=0.3,
            )
            with dspy.context(lm=lm, track_usage=True):
                result = self.content_synthesizer(
                    chart_insights=chart_insights,
                    table_content=table_content,
                    commentary_content=commentary_content,
                    analysis_prompt=analysis_prompt,
                    data_completeness=data_completeness,
                )

            return getattr(result, "commentary", "")

        except Exception as e:
            logger.error(f"Error synthesizing content: {e}")
            return ""


def process_table_content(
    table_config: Dict, scalars: Dict, constants: Optional[Dict] = None
) -> str:
    """
    Convert table configuration and data into structured JSON-like format for LLM analysis.

    Args:
        table_config: Table configuration from SectionContent
        scalars: Computed scalar values
        constants: Optional constants for template formatting

    Returns:
        Structured JSON-like text representation of table content
    """
    if not table_config.get("columns") or not table_config.get("sections"):
        return (
            'TABLE_DATA: { "status": "unavailable", "reason": "missing_configuration" }'
        )

    # Combine template variables
    template_vars = {**scalars}
    if constants:
        template_vars.update(constants)

    # Build structured data
    title = table_config.get("title")
    if title:
        table_title = title.replace(" ", "_").upper()
    else:
        table_title = "TABLE_DATA"
    structured_data = {}

    # Process each section
    for section in table_config["sections"]:
        section_title_raw = section.get("title")
        if section_title_raw:
            section_title = section_title_raw.replace(" ", "_").upper()
        else:
            section_title = f"SECTION_{len(structured_data) + 1}"
        section_data = {}

        # Process rows in this section
        for row_idx, row in enumerate(section.get("rows", [])):
            row_data = {}

            # Extract the primary identifier for the row (usually the first meaningful column)
            row_key = None
            for col in table_config["columns"]:
                col_id = col["id"]
                cell_value = row.get(col_id, "")

                # Skip empty columns for row identification
                if not cell_value:
                    continue

                try:
                    formatted_value = cell_value.format(**template_vars)
                except (KeyError, ValueError):
                    formatted_value = cell_value

                if formatted_value and not row_key:
                    # Use first non-empty column as row identifier, clean it up
                    row_key = (
                        str(formatted_value)
                        .replace(" ", "_")
                        .replace("/", "_per_")
                        .replace("(", "")
                        .replace(")", "")
                    )
                    break

            # Fallback to row index if no good identifier found
            if not row_key:
                row_key = f"row_{row_idx + 1}"

            # Process all columns for this row
            for col in table_config["columns"]:
                col_id = col["id"]
                header = col.get("header")
                col_header = header.replace(" ", "_").lower() if header else col_id

                cell_value = row.get(col_id, "")
                try:
                    formatted_value = cell_value.format(**template_vars)
                except (KeyError, ValueError):
                    formatted_value = cell_value

                if formatted_value:
                    row_data[col_header] = formatted_value

            if row_data:
                section_data[row_key] = row_data

        if section_data:
            structured_data[section_title] = section_data

    # Format as structured text
    if structured_data:
        import json

        try:
            # Format as clean JSON-like structure
            formatted_json = json.dumps(
                {table_title: structured_data}, indent=2, ensure_ascii=False
            )
            return formatted_json
        except (TypeError, ValueError):
            # Fallback if JSON serialization fails
            return f"{table_title}: {structured_data}"
    else:
        return f'{table_title}: {{ "status": "no_data" }}'


def process_data_ref_table_content(table_config: Dict, scalars: Dict) -> str:
    """
    Convert data reference table content into structured JSON-like format for LLM analysis.

    Args:
        table_config: Table configuration with data_ref
        scalars: Computed scalar values containing the referenced data

    Returns:
        Structured JSON-like text representation of dynamic table content
    """
    data_ref = table_config.get("data_ref")
    if not data_ref or data_ref not in scalars:
        return 'TABLE_DATA: { "status": "unavailable", "reason": "missing_data_reference" }'

    table_data = scalars[data_ref]
    if not isinstance(table_data, list) or not table_data:
        return 'TABLE_DATA: { "status": "empty", "reason": "no_events_found" }'

    # Build structured data
    title = table_config.get("title")
    if title:
        table_title = title.replace(" ", "_").upper()
    else:
        table_title = "TABLE_DATA"
    structured_data = {}

    # Process each event/row
    for i, event in enumerate(table_data):
        event_key = f"event_{i + 1}"
        event_data = {}

        if table_config.get("columns"):
            for col in table_config["columns"]:
                col_id = col["id"]
                header = col.get("header")
                col_header = header.replace(" ", "_").lower() if header else col_id
                value = event.get(col_id, "")

                # Format timestamps and numeric values
                if col_id in ["start", "end"] and value:
                    try:
                        if hasattr(value, "strftime"):
                            formatted_value = value.strftime("%Y-%m-%d %H:%M")
                        else:
                            formatted_value = str(value)
                    except:
                        formatted_value = str(value)
                elif col_id == "total_hours" and value:
                    try:
                        formatted_value = f"{float(value):.1f}h"
                    except:
                        formatted_value = str(value)
                else:
                    formatted_value = str(value)

                if formatted_value:
                    event_data[col_header] = formatted_value

        if event_data:
            structured_data[event_key] = event_data

    # Format as structured text
    if structured_data:
        import json

        try:
            # Format as clean JSON-like structure
            formatted_json = json.dumps(
                {table_title: structured_data}, indent=2, ensure_ascii=False
            )
            return formatted_json
        except (TypeError, ValueError):
            # Fallback if JSON serialization fails
            return f"{table_title}: {structured_data}"
    else:
        return f'{table_title}: {{ "status": "no_valid_data" }}'


def process_chart_content(
    chart_config: Dict, data_summary: Optional[Dict] = None
) -> str:
    """
    Convert chart configuration into readable description for LLM analysis.

    Args:
        chart_config: Chart configuration from SectionContent
        data_summary: Optional data summary statistics

    Returns:
        Readable description of chart content and configuration
    """
    text_parts = []

    # Basic chart information
    chart_title = chart_config.get("title", "Chart")
    text_parts.append(f"Chart: {chart_title}")

    # Chart options and configuration
    options = chart_config.get("options", {})

    # Chart type
    chart_type = options.get("chart_type", "line")
    text_parts.append(f"Type: {chart_type} chart")

    # Axes information
    if options.get("x_column"):
        text_parts.append(f"X-axis: {options['x_column']}")

    if options.get("y_columns"):
        y_cols = options["y_columns"]
        if isinstance(y_cols, list):
            text_parts.append(f"Y-axis: {', '.join(y_cols)}")
        else:
            text_parts.append(f"Y-axis: {y_cols}")

    # Additional chart configuration
    if options.get("secondary_y"):
        text_parts.append(f"Secondary Y-axis: {options['secondary_y']}")

    if options.get("color_column"):
        text_parts.append(f"Color grouping: {options['color_column']}")

    # Data processing information
    dataframe_source = chart_config.get("dataframe", "raw")
    text_parts.append(f"Data source: {dataframe_source} dataframe")

    # Data dependencies (filters/transforms)
    if chart_config.get("data_dependencies"):
        deps = chart_config["data_dependencies"]
        transform_info = []
        for dep in deps:
            transform = dep.get("transform", "")
            params = dep.get("params", {})
            if transform:
                if params:
                    param_str = ", ".join([f"{k}={v}" for k, v in params.items()])
                    transform_info.append(f"{transform}({param_str})")
                else:
                    transform_info.append(transform)

        if transform_info:
            text_parts.append(f"Data processing: {', '.join(transform_info)}")

    # Include data summary if available
    if data_summary:
        text_parts.append("Data characteristics:")
        for key, value in data_summary.items():
            text_parts.append(f"  {key}: {value}")

    return "\n".join(text_parts)


def calculate_data_completeness(dataframes: Dict, report_date: str) -> str:
    """
    Calculate data completeness description for commentary context.

    Args:
        dataframes: Dict of dataframes containing timestamp data
        report_date: Report date in YYYY-MM-DD format

    Returns:
        Data completeness description string
    """
    import pandas as pd

    try:
        # Use raw dataframe to determine data availability
        if "raw" not in dataframes or dataframes["raw"].empty:
            return "No data available"

        df = dataframes["raw"]
        if "timestamp" not in df.columns:
            return "No timestamp data available"

        # Get latest timestamp from data
        latest_timestamp = df["timestamp"].max()
        if pd.isna(latest_timestamp):
            return "No valid timestamp data"

        # Parse report date to get month info
        report_dt = pd.to_datetime(report_date)
        report_month_start = report_dt.replace(day=1)
        days_in_month = pd.Timestamp(report_dt.year, report_dt.month, 1).days_in_month

        # Convert latest_timestamp to datetime if needed and remove timezone
        if hasattr(latest_timestamp, "tz_localize"):
            latest_timestamp = latest_timestamp.tz_localize(None)
        elif hasattr(latest_timestamp, "tz_convert"):
            latest_timestamp = latest_timestamp.tz_convert(None)

        latest_dt = pd.to_datetime(latest_timestamp)

        # Check if data is from the report month
        if latest_dt.year != report_dt.year or latest_dt.month != report_dt.month:
            return f"Data through {latest_dt.strftime('%B %d, %Y')} (different month)"

        # Calculate days of data available
        days_available = latest_dt.day

        # Format the description
        month_name = latest_dt.strftime("%B")
        latest_date_str = latest_dt.strftime("%B %d")

        if days_available == days_in_month:
            return f"Complete month data ({month_name} 1-{days_in_month}, {days_in_month} of {days_in_month} days)"
        else:
            return f"Partial month data through {latest_date_str} ({days_available} of {days_in_month} days)"

    except Exception as e:
        logger.error(f"Error calculating data completeness: {e}")
        return "Data completeness unknown"


def extract_relevant_metrics(content_item_id: str, scalars: Dict) -> str:
    """
    Extract computed metrics relevant to a specific content item.

    Args:
        content_item_id: ID of the content item
        scalars: All computed scalar values

    Returns:
        Formatted string of relevant metrics
    """
    if not scalars:
        return "No computed metrics available"

    # For now, include all scalar values - in future versions this could be
    # made more sophisticated to filter based on content_item_id relationships
    metric_parts = []

    for key, value in scalars.items():
        # Format numeric values appropriately
        if isinstance(value, (int, float)):
            if abs(value) >= 1000:
                formatted_value = f"{value:,.1f}"
            elif abs(value) >= 1:
                formatted_value = f"{value:.1f}"
            else:
                formatted_value = f"{value:.3f}"
        else:
            formatted_value = str(value)

        metric_parts.append(f"{key}: {formatted_value}")

    return (
        "Computed metrics: " + ", ".join(metric_parts)
        if metric_parts
        else "No metrics computed"
    )
