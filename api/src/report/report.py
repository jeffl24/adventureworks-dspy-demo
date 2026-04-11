import pandas as pd
import numpy as np
from pydantic import BaseModel, field_validator
import matplotlib.pyplot as plt
import argparse
import logging
import os
import json
import subprocess
from typing import List, Dict, Optional, Callable
from abc import ABC, abstractmethod

from .chart_components import create_chart_from_config
from .commentary import (
    CommentaryGenerator,
    process_table_content,
    process_data_ref_table_content,
    process_chart_content,
    extract_relevant_metrics,
    calculate_data_completeness,
)
from src.utilities.computation_sandbox import Sandbox
from src.utilities.computation_sandbox import RestrictedSeries
from src.utilities.config_loader import load_json_config
from src.utilities.timescale_loader import load_data

logging.basicConfig(level=logging.INFO)


class Computation(BaseModel):
    name: str
    type: str
    expression: str
    source_df: Optional[str] = "raw"
    dest_df: Optional[str] = None

    @field_validator("type")
    @classmethod
    def validate_type(cls, v):
        if v not in ["col", "agg", "constant", "bin"]:
            raise ValueError("Invalid computation type")
        return v


class TableSection(BaseModel):
    title: Optional[str] = None
    rows: List[Dict[str, str]]  # Each row maps column_id -> value_expression


class SectionContent(BaseModel):
    type: str  # "chart", "table", or "commentary"
    id: str
    title: Optional[str] = None
    # Chart fields
    dataframe: Optional[str] = "raw"  # Which dataframe to use for charts
    data_dependencies: Optional[List[Dict]] = None
    options: Optional[Dict] = None
    # Table fields
    columns: Optional[List[Dict[str, str]]] = (
        None  # [{"id": "units", "header": "UNITS"}, ...]
    )
    sections: Optional[List[TableSection]] = None
    data_ref: Optional[str] = None  # Reference to computed data in scalars
    # Commentary fields
    prompt: Optional[str] = None  # Commentary generation prompt
    references: Optional[List[str]] = None  # Referenced content item IDs

    @field_validator("type")
    @classmethod
    def validate_type(cls, v):
        if v not in ["chart", "table", "commentary"]:
            raise ValueError(
                "Invalid content type. Must be 'chart', 'table', or 'commentary'"
            )
        return v


class Section(BaseModel):
    title: str
    commentary_template: Optional[str] = None
    content: List[SectionContent]


class CoverPage(BaseModel):
    vendor_image: str
    customer_image: str
    customer_name: str
    plant_name: str
    plant_short_name: str
    plant_location: str
    plant_image: str


class Config(BaseModel):
    constants: Optional[Dict] = {}
    dataframes: Optional[Dict[str, Dict]] = {"raw": {"source": "database"}}
    computations: List[Computation]
    sections: List[Section]
    cover_page: CoverPage


class DataSource(ABC):
    """Abstract base class for data sources."""

    @abstractmethod
    def get_raw_data(
        self, report_date: str, progress_callback: Optional[Callable] = None
    ) -> pd.DataFrame:
        """Load raw data and return DataFrame with timestamp column."""
        pass


class DatabaseDataSource(DataSource):
    """Data source that loads data from TimescaleDB using loader.py."""

    def __init__(
        self,
        db_url: str,
        mapping_config_path: str = "mapping_config.json",
        batch_size: int = 20,
    ):
        self.db_url = db_url
        self.mapping_config_path = mapping_config_path
        self.batch_size = batch_size

    def get_raw_data(
        self, report_date: str, progress_callback: Optional[Callable] = None
    ) -> pd.DataFrame:
        # Load mapping configuration (local or S3)
        config = load_json_config(self.mapping_config_path)

        # Convert report_date (YYYY-MM-DD) to datetime object for loader
        report_dt = pd.to_datetime(report_date)
        end_month_dt = report_dt.replace(
            day=1
        )  # Use first day of month as datetime object

        # Load data using loader.py with progress callback
        logging.info(
            f"Loading data from database for month: {end_month_dt.strftime('%Y-%m')}"
        )
        df = load_data(
            config, end_month_dt, self.db_url, self.batch_size, progress_callback
        )

        # Convert hour index to timestamp column
        df.reset_index(inplace=True)
        df.rename(columns={"hour": "timestamp"}, inplace=True)

        # Convert timezone-aware timestamps to timezone-naive for compatibility
        try:
            if df["timestamp"].dt.tz is not None:
                df["timestamp"] = df["timestamp"].dt.tz_convert(None)
                logging.info("Converted timezone-aware timestamps to timezone-naive")
        except (AttributeError, TypeError):
            # Not a timezone-aware datetime, continue without conversion
            pass

        # Filter up to end of report_date
        report_dt = pd.to_datetime(report_date).replace(hour=23, minute=59, second=59)
        df = df[df["timestamp"] <= report_dt]

        # Sort by timestamp
        df = df.sort_values("timestamp")

        return df


def create_data_source(data_source_type: str, **kwargs) -> DataSource:
    """Factory function to create appropriate DataSource instance."""
    if data_source_type == "database":
        db_url = kwargs.get("db_url")
        if not db_url:
            raise ValueError("db_url is required for database data source")
        mapping_config = kwargs.get("mapping_config", "mapping_config.json")
        batch_size = kwargs.get("batch_size", 20)
        return DatabaseDataSource(db_url, mapping_config, batch_size)
    else:
        raise ValueError(f"Unknown data source type: {data_source_type}")


# Transform registry
def filter_by_date(df: pd.DataFrame, days: int, report_date: str) -> pd.DataFrame:
    dt = pd.to_datetime(report_date)
    return df[df["timestamp"] >= dt - pd.Timedelta(days=days)]


def filter_by_current_month(
    df: pd.DataFrame, report_date: str, **kwargs
) -> pd.DataFrame:
    """Filter dataframe to only include data from the current month of the report_date."""
    if df.empty:
        return df

    dt = pd.to_datetime(report_date)
    return df[
        (df["timestamp"].dt.month == dt.month) & (df["timestamp"].dt.year == dt.year)
    ]


def aggregate_to_daily(df: pd.DataFrame, **kwargs) -> pd.DataFrame:
    """Aggregate raw data to daily averages, returning one row per day."""
    if df.empty:
        return df

    # Extract date from timestamp
    df_daily = df.copy()
    df_daily["date"] = df_daily["timestamp"].dt.date

    # Group by date and aggregate numeric columns
    numeric_cols = df_daily.select_dtypes(include=[np.number]).columns
    daily_agg = df_daily.groupby("date")[numeric_cols].mean().reset_index()

    # Convert date back to timestamp (start of day)
    daily_agg["timestamp"] = pd.to_datetime(daily_agg["date"])
    daily_agg = daily_agg.drop("date", axis=1)

    return daily_agg.sort_values("timestamp")


transforms_registry = {
    "filter_by_date": filter_by_date,
    "filter_by_current_month": filter_by_current_month,
    "aggregate_to_daily": aggregate_to_daily,
}


def build_dataframes(
    config: Config, raw_df: pd.DataFrame, report_date: str
) -> Dict[str, pd.DataFrame]:
    """Build all configured dataframes in dependency order."""
    dataframes = {}

    # Start with raw dataframe
    dataframes["raw"] = raw_df.copy()

    # Initialize other dataframes as empty with timestamp column
    if config.dataframes:
        for df_name, df_config in config.dataframes.items():
            if df_name != "raw" and df_config.get("source") == "computed":
                # Create empty dataframe with timestamp column
                dataframes[df_name] = pd.DataFrame(columns=["timestamp"])

    return dataframes


def generate_table_latex(
    table: SectionContent, scalars: Dict, constants: Optional[Dict]
) -> str:
    """Generate LaTeX table code with styled section headers."""
    if not table.columns or not table.sections:
        return ""

    # Combine template variables - same approach as sandbox
    template_vars = {**scalars, **(constants or {})}

    # Build column specification with vertical borders
    num_cols = len(table.columns)
    col_spec = "|" + "l|" * num_cols

    latex_parts = []
    latex_parts.append(f"\\begin{{longtable}}{{{col_spec}}}")
    latex_parts.append("\\hline")

    for table_section in table.sections:
        # Add section header row with purple styling
        latex_parts.append("\\rowcolor{primary}")
        header_cells = []
        for i, col in enumerate(table.columns):
            if (
                i == 0 and table_section.title
            ):  # First column gets section title only if title exists
                header_cells.append(
                    f"\\tablesectionheadertext{{{table_section.title}}}"
                )
            else:
                header_cells.append(f"\\tablesectionheadertext{{{col['header']}}}")

        latex_parts.append(" & ".join(header_cells) + " \\\\")
        latex_parts.append("\\hline")

        # Add data rows for this section
        for row in table_section.rows:
            row_cells = []
            for col in table.columns:
                cell_value = row.get(col["id"], "")
                # Format cell value using template variables
                try:
                    formatted_value = cell_value.format(**template_vars)
                except (KeyError, ValueError):
                    formatted_value = cell_value

                # Escape LaTeX special characters
                formatted_value = escape_latex_text(formatted_value)
                row_cells.append(f"\\tablerow{{{formatted_value}}}")

            latex_parts.append(" & ".join(row_cells) + " \\\\")
            latex_parts.append("\\hline")

    latex_parts.append("\\end{longtable}")
    return "\n".join(latex_parts)


def escape_latex_text(text: str) -> str:
    """Escape LaTeX special characters in text."""
    if not isinstance(text, str):
        text = str(text)

    # Handle backslashes first
    text = text.replace("\\", r"\textbackslash{}")

    # Handle other special characters
    chars = {
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "^": r"\textasciicircum{}",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "<": r"\textless{}",
        ">": r"\textgreater{}",
    }
    for char, escape in chars.items():
        text = text.replace(char, escape)

    return text


def generate_data_ref_table_latex(
    table: SectionContent, scalars: Dict, constants: Optional[Dict]
) -> str:
    """Generate LaTeX table code for tables that reference computed data."""
    if not table.columns or not table.data_ref:
        return ""

    # Get the computed data from scalars
    if table.data_ref not in scalars:
        logging.error(f"Data reference '{table.data_ref}' not found in scalars")
        return ""

    table_data = scalars[table.data_ref]

    # The data should be a list of dictionaries from extract_downtime_events
    if not isinstance(table_data, list):
        logging.error(
            f"Data reference '{table.data_ref}' should be a list, got {type(table_data)}"
        )
        return ""

    # Build LaTeX table with purple header styling like static tables
    num_cols = len(table.columns)
    col_spec = "|" + "l|" * num_cols

    latex_parts = []
    latex_parts.append(f"\\begin{{longtable}}{{{col_spec}}}")
    latex_parts.append("\\hline")

    # Add purple header row with proper styling
    latex_parts.append("\\rowcolor{primary}")
    header_cells = []
    for col in table.columns:
        header_cells.append(f"\\tablesectionheadertext{{{col['header']}}}")

    latex_parts.append(" & ".join(header_cells) + " \\\\")
    latex_parts.append("\\hline")

    if not table_data:
        # No data found - add a row indicating this
        row_cells = []
        for i, col in enumerate(table.columns):
            if i == 0:  # First column gets the message
                row_cells.append(f"\\tablerow{{No downtime events recorded}}")
            else:
                row_cells.append(f"\\tablerow{{-}}")

        latex_parts.append(" & ".join(row_cells) + " \\\\")
        latex_parts.append("\\hline")
    else:
        # Add data rows for each event
        for event_idx, event in enumerate(table_data):
            row_cells = []
            for col in table.columns:
                col_id = col["id"]
                cell_value = event.get(col_id, "")

                # Handle description column as editable PDF form field
                if col_id == "description":
                    # Escape the value for LaTeX form field
                    escaped_value = escape_latex_text(str(cell_value))
                    # Create a unique field name for this row
                    field_name = f"downtime_desc_{event_idx}"
                    # Create TextField with pre-populated value
                    form_field = f"\\TextField[name={field_name}, value={{{escaped_value}}}, width=4cm, height=0.5cm, borderwidth=1]{{}}"
                    row_cells.append(form_field)
                # Format timestamps for start and end columns
                elif col_id in ["start", "end"] and pd.notna(cell_value):
                    try:
                        # Handle different timestamp formats
                        if isinstance(cell_value, str):
                            # Try to parse string timestamps
                            dt = pd.to_datetime(cell_value)
                        elif hasattr(cell_value, "strftime"):
                            # Already a datetime-like object
                            dt = cell_value
                        else:
                            # Try converting via pandas
                            dt = pd.to_datetime(cell_value)

                        # Format as readable date-time
                        formatted_value = dt.strftime("%Y-%m-%d %H:%M")
                    except Exception as e:
                        logging.warning(f"Error formatting timestamp {cell_value}: {e}")
                        # Fallback - convert to string and clean up
                        formatted_value = str(cell_value)
                        # Remove timezone info if present
                        if "+" in formatted_value:
                            formatted_value = formatted_value.split("+")[0]
                        if "T" in formatted_value:
                            formatted_value = formatted_value.replace("T", " ")

                    # Escape LaTeX special characters
                    escaped_value = escape_latex_text(formatted_value)
                    row_cells.append(f"\\tablerow{{{escaped_value}}}")
                elif col_id == "total_hours":
                    # Format hours as a number
                    try:
                        formatted_value = f"{float(cell_value):.2f}"
                    except (ValueError, TypeError):
                        formatted_value = str(cell_value)

                    # Escape LaTeX special characters
                    escaped_value = escape_latex_text(formatted_value)
                    row_cells.append(f"\\tablerow{{{escaped_value}}}")
                else:
                    # Default handling for other columns
                    escaped_value = escape_latex_text(str(cell_value))
                    row_cells.append(f"\\tablerow{{{escaped_value}}}")

            latex_parts.append(" & ".join(row_cells) + " \\\\")
            latex_parts.append("\\hline")

    latex_parts.append("\\end{longtable}")
    return "\n".join(latex_parts)


def generate_markdown_report(
    config: Config,
    dataframes: Dict[str, pd.DataFrame],
    scalars: Dict,
    output_dir: str,
    report_date: str,
    progress_callback: Optional[Callable] = None,
) -> str:
    """Generate markdown report content."""
    md_parts = []

    # YAML frontmatter for cover page
    # Copy cover page images to output directory
    import shutil

    # Use path relative to this file's location for images
    current_file_dir = os.path.dirname(os.path.abspath(__file__))

    # Copy images if they exist
    images_to_copy = [
        config.cover_page.vendor_image,
        config.cover_page.plant_image,
        config.cover_page.customer_image,
    ]

    for img_path in images_to_copy:
        src_path = os.path.join(current_file_dir, img_path)
        if os.path.exists(src_path):
            # Use just the filename for destination, not the full nested path
            dst_path = os.path.join(output_dir, os.path.basename(img_path))
            try:
                shutil.copy2(src_path, dst_path)
                logging.info(f"Copied {img_path} to output directory")
            except Exception as e:
                logging.warning(f"Failed to copy {img_path}: {e}")

    md_parts.append("---")
    md_parts.append(
        f"vendor_logo: '{os.path.basename(config.cover_page.vendor_image)}'"
    )
    md_parts.append(f"plant_image: '{os.path.basename(config.cover_page.plant_image)}'")
    md_parts.append(f"title: '{config.cover_page.customer_name}'")
    md_parts.append(f"subtitle: '{config.cover_page.plant_name}'")
    md_parts.append(f"location: '{config.cover_page.plant_location}'")
    md_parts.append(f"date: '{report_date}'")
    md_parts.append(
        f"customer_logo: '{os.path.basename(config.cover_page.customer_image)}'"
    )
    md_parts.append(f"plant_short_name: '{config.cover_page.plant_short_name}'")
    md_parts.append("---")
    md_parts.append("")

    # Registry to store processed commentary for cross-references
    processed_commentary = {}

    # Count total content items for progress tracking
    total_content_items = sum(len(s.content) for s in config.sections)
    content_processed = 0

    # Content sections
    for section in config.sections:
        md_parts.append(f"# {section.title}")
        md_parts.append("")

        # Process content items (charts, tables, and commentary)
        for content_item in section.content:
            if content_item.type == "chart":
                # Handle charts - use specified dataframe or default to raw
                chart_dataframe = getattr(content_item, "dataframe", "raw")
                if chart_dataframe not in dataframes:
                    logging.warning(
                        f"Chart {content_item.id} references unknown dataframe '{chart_dataframe}', using raw"
                    )
                    chart_dataframe = "raw"

                df_copy = dataframes[chart_dataframe].copy()
                if content_item.data_dependencies:
                    for dep in content_item.data_dependencies:
                        trans = dep["transform"]
                        params = dep.get("params", {})
                        if trans not in transforms_registry:
                            raise ValueError(f"Unknown transform: {trans}")
                        func = transforms_registry[trans]
                        try:
                            df_copy = func(df_copy, **params, report_date=report_date)
                        except Exception as e:
                            logging.error(
                                f"Error applying transform {trans} for chart {content_item.id}: {e}"
                            )
                            df_copy = pd.DataFrame()  # Empty on error

                chart_path = generate_chart(content_item, df_copy, output_dir, "pdf")
                md_parts.append(f"![{content_item.title}]({chart_path})")
                md_parts.append("")

            elif content_item.type == "table":
                # Handle tables
                if content_item.data_ref:
                    # Handle dynamic tables that reference computed data
                    table_latex = generate_data_ref_table_latex(
                        content_item, scalars, config.constants
                    )
                else:
                    # Handle static tables with sections
                    table_latex = generate_table_latex(
                        content_item, scalars, config.constants
                    )

                # Wrap in LaTeX code block for Pandoc
                md_parts.append("```{=latex}")
                md_parts.append(table_latex)
                md_parts.append("```")
                md_parts.append("")

            elif content_item.type == "commentary":
                # Handle individual commentary items
                commentary_text = generate_commentary(
                    content_item,
                    config.sections,  # Pass all sections for cross-references
                    dataframes,
                    scalars,
                    config.constants,
                    output_dir,
                    report_date,
                    processed_commentary,  # Pass processed commentary dict
                )

                if commentary_text:
                    # Store the generated commentary for later references
                    processed_commentary[content_item.id] = commentary_text

                    escaped_commentary = escape_latex(commentary_text)
                    # Use LaTeX command for editable commentary
                    md_parts.append("```{=latex}")
                    md_parts.append("\\editablecommentary{" + escaped_commentary + "}")
                    md_parts.append("```")
                    md_parts.append("")
                    logging.info(
                        f"Added individual commentary for item '{content_item.id}' in section '{section.title}'"
                    )

            # Update progress after processing each content item
            content_processed += 1
            if total_content_items > 0:
                # Progress from 30% to 70% based on content items processed
                content_progress = 30 + int(
                    (content_processed / total_content_items) * 50
                )
                _progress_update(progress_callback, content_progress)

    return "\n".join(md_parts)


# Escape LaTeX special characters in commentary
def escape_latex(text):
    """Escape LaTeX special characters."""
    # First handle backslashes (must be first)
    text = text.replace("\\", r"\textbackslash{}")

    # Then handle other special characters
    chars = {
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "^": r"\textasciicircum{}",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
    }
    for char, escape in chars.items():
        text = text.replace(char, escape)

    # Handle newlines by converting them to LaTeX line breaks
    text = text.replace("\n", r"\\")

    return text


def generate_pandoc_outputs(md_file: str, output_dir: str) -> None:
    """Generate output file(s) using Pandoc."""
    # Use path relative to this file's location for templates
    current_file_dir = os.path.dirname(os.path.abspath(__file__))
    templates_dir = os.path.join(current_file_dir, "templates")

    try:
        # Generate PDF with custom template
        output_dir_abs = os.path.abspath(output_dir)
        pdf_template_path = os.path.join(templates_dir, "pdf-template.tex")
        pdf_cmd = [
            "pandoc",
            "report.md",  # Use relative path from output directory
            "-o",
            "report.pdf",
            "--template",
            pdf_template_path,
        ]
        subprocess.run(pdf_cmd, check=True, cwd=output_dir_abs)
        logging.info(
            f"PDF report generated at {os.path.join(output_dir, 'report.pdf')}"
        )

    except subprocess.CalledProcessError as e:
        logging.error(f"Pandoc error: {e}")
        raise
    except FileNotFoundError:
        logging.error("Pandoc not found. Please install Pandoc to generate reports.")
        raise


def generate_commentary(
    content_item: SectionContent,
    all_sections: List[Section],
    dataframes: Dict[str, pd.DataFrame],
    scalars: Dict,
    constants: Optional[Dict],
    output_dir: str,
    report_date: str,
    processed_commentary: Optional[Dict[str, str]] = None,
) -> str:
    """
    Generate unified commentary using two-stage processing for multiple referenced content items.

    Args:
        content_item: Individual commentary item to process
        all_sections: All sections for cross-section references
        dataframes: All available dataframes
        scalars: Computed scalar values
        constants: Optional constants
        output_dir: Output directory for accessing chart images
        report_date: Report date
        processed_commentary: Dict of already processed commentary items

    Returns:
        Unified commentary text synthesizing all referenced content
    """
    if not content_item.references or not content_item.prompt:
        logging.warning(
            f"Commentary item {content_item.id} missing references or prompt"
        )
        return ""

    commentary_generator = CommentaryGenerator()
    processed_commentary = processed_commentary or {}

    # Calculate data completeness for context
    data_completeness = calculate_data_completeness(dataframes, report_date)
    logging.info(f"Data completeness for {content_item.id}: {data_completeness}")

    # Collect content by type for two-stage processing
    chart_insights = []
    table_content = []
    commentary_content = []

    for ref_id in content_item.references:
        # Find the referenced content item across all sections
        ref_content = None

        for search_section in all_sections:
            for content in search_section.content:
                if content.id == ref_id:
                    ref_content = content
                    break
            if ref_content:
                break

        if not ref_content:
            logging.warning(
                f"Referenced content item '{ref_id}' not found in any section"
            )
            continue

        # Process based on content type
        if ref_content.type == "chart":
            # Stage 1: Individual chart analysis
            chart_description = process_chart_content(ref_content.dict())
            chart_image_path = os.path.join(
                output_dir, "charts", f"{ref_content.id}.png"
            )

            # Check if chart image exists
            if not os.path.exists(chart_image_path):
                chart_image_path = None
                logging.warning(f"Chart image not found for {ref_content.id}")

            try:
                insights = commentary_generator.analyze_chart(
                    chart_description=chart_description,
                    chart_image_path=chart_image_path,
                    analysis_focus=content_item.prompt,
                    data_completeness=data_completeness,
                )

                if insights:
                    chart_insights.append(insights)
                    logging.info(f"Analyzed chart '{ref_id}' for {content_item.id}")
                else:
                    logging.warning(f"No insights generated for chart '{ref_id}'")

            except Exception as e:
                logging.error(f"Error analyzing chart '{ref_id}': {e}")
                continue

        elif ref_content.type == "table":
            # Process table content for synthesis stage
            try:
                if ref_content.data_ref:
                    content_text = process_data_ref_table_content(
                        ref_content.dict(), scalars
                    )
                else:
                    content_text = process_table_content(
                        ref_content.dict(), scalars, constants
                    )

                if content_text:
                    table_content.append(content_text)
                    logging.info(f"Processed table '{ref_id}' for {content_item.id}")

            except Exception as e:
                logging.error(f"Error processing table '{ref_id}': {e}")
                continue

        elif ref_content.type == "commentary":
            # Include previous commentary for synthesis
            if ref_id in processed_commentary:
                commentary_content.append(processed_commentary[ref_id])
                logging.info(f"Referenced processed commentary '{ref_id}'")
            else:
                logging.warning(
                    f"Commentary reference '{ref_id}' not yet processed - skipping forward reference"
                )
                continue

        else:
            logging.warning(
                f"Unknown content type '{ref_content.type}' for reference '{ref_id}'"
            )
            continue

    # Stage 2: Synthesize all content into unified commentary
    if not chart_insights and not table_content and not commentary_content:
        logging.warning(f"No valid content found for commentary {content_item.id}")
        return ""

    try:
        unified_commentary = commentary_generator.generate_unified_commentary(
            chart_insights=chart_insights,
            table_content=table_content,
            commentary_content=commentary_content,
            analysis_prompt=content_item.prompt,
            data_completeness=data_completeness,
        )

        if unified_commentary:
            logging.info(
                f"Generated unified commentary for {content_item.id} from "
                f"{len(chart_insights)} charts, {len(table_content)} tables, "
                f"{len(commentary_content)} commentary references"
            )
            return unified_commentary
        else:
            logging.warning(f"Empty unified commentary generated for {content_item.id}")
            return ""

    except Exception as e:
        logging.error(f"Error generating unified commentary for {content_item.id}: {e}")
        return ""


def generate_chart(
    chart: SectionContent, df: pd.DataFrame, output_dir: str, format_type: str = "web"
) -> str:
    """Generate chart and save as PNG file, return relative path."""
    # Brand colors
    brand_colors = [
        "#342B84",  # Primary: purple
        "#3B96BF",  # Secondary: blue
        "#A89EE4",  # lighter version of primary
        "#A6D9EC",  # lighter version of secondary
        "#C03EE7",  # Other brand color
    ]

    # Optimize dimensions based on output format
    # if format_type == "pdf":
    #    figsize = (6, 4)  # Compact print-optimized for multiple charts per page
    #    dpi = 300
    # else:
    figsize = (10, 6)  # Web-optimized
    dpi = 200  # Increased from 100 to improve text readability, especially superscripts

    fig, ax = plt.subplots(figsize=figsize, dpi=dpi)

    # Use component-based chart system
    chart_config = {"title": chart.title}
    if chart.options:
        chart_config.update(chart.options)
    create_chart_from_config(chart_config, df, brand_colors, ax)

    plt.tight_layout()

    # Save chart as PNG file
    charts_dir = os.path.join(output_dir, "charts")
    os.makedirs(charts_dir, exist_ok=True)
    chart_path = os.path.join(charts_dir, f"{chart.id}.png")
    fig.savefig(chart_path, bbox_inches="tight", dpi=dpi)
    plt.close(fig)

    # Return relative path for markdown
    return f"charts/{chart.id}.png"


def _progress_update(progress_callback: Optional[Callable], progress: int) -> None:
    """Update progress, ignoring any errors."""
    if progress_callback:
        try:
            progress_callback(progress)
        except Exception as e:
            # Log the error but don't let progress reporting break report generation
            logging.warning(f"Progress callback failed at {progress}%: {e}")


def generate_complete_report(
    config_path: str,
    report_date: str,
    output_dir: str,
    db_url: str,
    mapping_config_path: str = "mapping_config.json",
    batch_size: int = 10,
    progress_callback: Optional[Callable] = None,
) -> bytes:
    """
    Generate a complete PDF report.

    Args:
        config_path: Path to the report configuration JSON file
        report_date: Report date in YYYY-MM-DD format
        output_dir: Output directory for generated files
        db_url: Database connection URL
        mapping_config_path: Path to sensor mapping configuration
        batch_size: Batch size for database queries
        progress_callback: Optional callback function to report progress (int) -> None

    Returns:
        bytes: The generated PDF content

    Raises:
        Exception: If report generation fails
    """
    # Load and validate config (local or S3)
    json_data = load_json_config(config_path)
    config = Config.model_validate(json_data)

    # Create output dir
    os.makedirs(output_dir, exist_ok=True)

    # Create database data source
    try:
        ds = create_data_source(
            "database",
            db_url=db_url,
            mapping_config=mapping_config_path,
            batch_size=batch_size,
        )
        logging.info("Using database data source")
    except Exception as e:
        logging.error(f"Error creating data source: {e}")
        raise

    # Fetch raw data
    try:
        raw_df = ds.get_raw_data(report_date, progress_callback)
        logging.info(f"Loaded columns: {list(raw_df.columns)}")
        _progress_update(progress_callback, 20)  # Raw data loading complete
    except Exception as e:
        logging.error(f"Error fetching raw data: {e}")
        raise

    if raw_df.empty:
        logging.warning("Raw data is empty")

    # Build all configured dataframes
    dataframes = build_dataframes(config, raw_df, report_date)
    scalars = {}

    # Calculate days in month for report_date (secure approach)
    report_dt = pd.to_datetime(report_date)
    days_in_month = pd.Timestamp(report_dt.year, report_dt.month, 1).days_in_month

    for comp in config.computations:
        expression = comp.expression
        comp_type = comp.type

        if comp_type == "bin":
            # Bin computation: transfer data between dataframes
            source_df_name = comp.source_df
            dest_df_name = comp.dest_df

            if not source_df_name or not dest_df_name:
                logging.error(
                    f"Bin computation {comp.name} missing source_df or dest_df"
                )
                continue

            if source_df_name not in dataframes:
                logging.error(
                    f"Source dataframe '{source_df_name}' not found for computation {comp.name}"
                )
                continue

            if dest_df_name not in dataframes:
                logging.error(
                    f"Destination dataframe '{dest_df_name}' not found for computation {comp.name}"
                )
                continue

            source_df = dataframes[source_df_name]

            # Pass secure parameters to sandbox
            params = {"report_date": report_date, "days_in_month": days_in_month}
            sandbox = Sandbox(df=source_df, constants=config.constants, params=params)

            try:
                # Execute bin expression in sandbox
                result = sandbox.execute(expression)

                # Extract the underlying Series if it's a RestrictedSeries
                if isinstance(result, RestrictedSeries):
                    result_series = result._series
                else:
                    result_series = result

                # Add the computed column to destination dataframe
                if len(dataframes[dest_df_name]) == 0:
                    # If destination is empty, create with proper timestamp alignment
                    # Convert date index back to timestamp for consistency
                    if hasattr(result_series, "index") and len(result_series) > 0:
                        timestamps = pd.to_datetime(result_series.index)
                        dataframes[dest_df_name] = pd.DataFrame(
                            {
                                "timestamp": timestamps,
                                comp.name: result_series.values,
                            }
                        )
                    else:
                        # Fallback for empty results
                        dataframes[dest_df_name] = pd.DataFrame(
                            {
                                "timestamp": pd.Series(dtype="datetime64[ns]"),
                                comp.name: pd.Series(dtype="float64"),
                            }
                        )
                else:
                    # Add column to existing dataframe - need to align by timestamp
                    if hasattr(result_series, "index") and len(result_series) > 0:
                        # Convert dates to timestamps for merging
                        temp_df = pd.DataFrame(
                            {
                                "timestamp": pd.to_datetime(result_series.index),
                                comp.name: result_series.values,
                            }
                        )
                        # Merge with existing dataframe on timestamp
                        dataframes[dest_df_name] = (
                            dataframes[dest_df_name]
                            .merge(temp_df, on="timestamp", how="outer")
                            .sort_values("timestamp")
                        )

                logging.info(f"Successfully computed bin operation {comp.name}")

            except Exception as e:
                logging.error(f"Error in bin computation {comp.name}: {e}")
                raise

        else:
            # Regular col/agg/constant computations
            source_df_name = comp.source_df

            if source_df_name not in dataframes:
                logging.warning(
                    f"Source dataframe '{source_df_name}' not found for computation {comp.name}, using raw"
                )
                source_df_name = "raw"

            df_for_computation = dataframes[source_df_name]

            # For aggregate/constant computations (scalars), use current month filtered data
            if comp_type in ["agg", "constant"]:
                df_for_computation = filter_by_current_month(
                    df_for_computation, report_date
                )
                logging.info(
                    f"Applied current month filtering for scalar computation: {comp.name}"
                )

            # Pass secure parameters to sandbox
            params = {"report_date": report_date, "days_in_month": days_in_month}
            sandbox = Sandbox(
                df=df_for_computation, constants=config.constants, params=params
            )

            try:
                # Execute expression in sandbox
                result = sandbox.execute(expression)
                if comp_type == "col":
                    # For column computations, add to the source dataframe

                    if isinstance(result, RestrictedSeries):
                        # Safely extract the underlying Series for DataFrame storage
                        dataframes[source_df_name][comp.name] = result._series
                    else:
                        dataframes[source_df_name][comp.name] = result
                else:  # aggregate or constant
                    scalars[comp.name] = result
                logging.info(f"Successfully computed {comp.name}")
            except Exception as e:
                logging.error(f"Error in computation {comp.name}: {e}")
                raise

    _progress_update(progress_callback, 30)  # Data computations complete

    # Generate markdown report
    markdown_content = generate_markdown_report(
        config, dataframes, scalars, output_dir, report_date, progress_callback
    )
    _progress_update(progress_callback, 80)  # Report assembly complete

    # Save markdown file
    md_path = os.path.join(output_dir, "report.md")
    with open(md_path, "w") as f:
        f.write(markdown_content)
    logging.info(f"Markdown report generated at {md_path}")

    # Generate report(s) using Pandoc
    try:
        generate_pandoc_outputs(md_path, output_dir)
        _progress_update(progress_callback, 90)  # PDF generation complete
    except Exception as e:
        logging.error(f"Failed to generate Pandoc outputs: {e}")
        raise

    # Read and return the generated PDF
    pdf_path = os.path.join(output_dir, "report.pdf")
    if not os.path.exists(pdf_path):
        raise ValueError("PDF generation failed - file not found")

    with open(pdf_path, "rb") as f:
        pdf_content = f.read()

    logging.info(f"Generated PDF report ({len(pdf_content)} bytes)")
    return pdf_content


def main():
    parser = argparse.ArgumentParser(
        description="Generate reports for water treatment plants."
    )
    parser.add_argument("--config", required=True, help="Path to config JSON file")
    parser.add_argument(
        "--report_date", required=True, help="Report date in YYYY-MM-DD format"
    )
    parser.add_argument("--output_dir", required=True, help="Output directory")

    # Data source configuration
    parser.add_argument(
        "--data_source",
        choices=["database"],
        default="database",
        help="Data source type (default: database)",
    )

    # Database-specific arguments (required when using database)
    parser.add_argument(
        "--db", help="Database connection URL (required for database data source)"
    )
    parser.add_argument(
        "--mappings",
        help="Path to mapping configuration file",
    )
    parser.add_argument(
        "--batch",
        type=int,
        default=10,
        help="Batch size for database queries (default: 10)",
    )

    args = parser.parse_args()

    # Validate arguments
    if args.data_source == "database":
        if not args.db:
            parser.error("--db is required when using database data source")
        if not args.mappings:
            parser.error("--mappings is required when using database data source")

    # Use the new generate_complete_report function for database data source
    if args.data_source == "database":
        try:
            generate_complete_report(
                config_path=args.config,
                report_date=args.report_date,
                output_dir=args.output_dir,
                db_url=args.db,
                mapping_config_path=args.mappings,
                batch_size=args.batch,
            )
        except Exception as e:
            logging.error(f"Failed to generate report: {e}")
            raise
    else:
        parser.error("Only database source is supported")


if __name__ == "__main__":
    main()
