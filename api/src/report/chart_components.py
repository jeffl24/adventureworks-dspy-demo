"""
Modular chart component system for generating matplotlib charts.
"""

import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import pandas as pd
from typing import List, Dict, Any


class ChartComponent:
    """Base class for chart components."""

    def render(self, ax, df, x_column, config, brand_colors):
        """Render this component on the given axes."""
        raise NotImplementedError

    def get_y_values(self, df, config):
        """Get all Y values for axis limit calculation."""
        return []


class LineComponent(ChartComponent):
    """Component for rendering line plots."""

    def render(self, ax, df, x_column, config, brand_colors):
        y_values = []
        for i, line_config in enumerate(config):
            column = line_config["column"]
            label = line_config.get("label", column)
            style = line_config.get("style", "solid")
            color_index = line_config.get("color_index", i)
            # Map style names to matplotlib linestyle
            linestyle_map = {
                "solid": "-",
                "dashed": "--",
                "dotted": ":",
                "dashdot": "-.",
            }
            linestyle = linestyle_map.get(style, "-")
            if column in df.columns:
                color = brand_colors[color_index % len(brand_colors)]
                ax.plot(
                    df[x_column],
                    df[column],
                    label=label,
                    color=color,
                    linewidth=2,
                    linestyle=linestyle,
                )
                y_values.extend(df[column].dropna().values)
        return y_values


class BarComponent(ChartComponent):
    """Component for rendering bar charts."""

    def render(self, ax, df, x_column, config, brand_colors):
        y_values = []
        for i, bar_config in enumerate(config):
            column = bar_config["column"]
            label = bar_config.get("label", column)
            color_index = bar_config.get("color_index", i)
            if column in df.columns:
                color = brand_colors[color_index % len(brand_colors)]
                ax.bar(df[x_column], df[column], label=label, color=color, alpha=0.8)
                y_values.extend(df[column].dropna().values)
        return y_values


class StackedBarComponent(ChartComponent):
    """Component for rendering stacked bar charts."""

    def render(self, ax, df, x_column, config, brand_colors, bar_width=0.5):
        y_values = []
        bottom_values = None
        for i, bar_config in enumerate(config):
            column = bar_config["column"]
            label = bar_config.get("label", column)
            color_index = bar_config.get("color_index", i)
            if column in df.columns:
                color = brand_colors[color_index % len(brand_colors)]
                if bottom_values is None:
                    # First bar (bottom of stack)
                    ax.bar(
                        df[x_column],
                        df[column],
                        label=label,
                        color=color,
                        alpha=0.8,
                        align="center",
                        width=bar_width,
                    )
                    bottom_values = df[column].values.copy()
                else:
                    # Subsequent bars (stacked on top)
                    ax.bar(
                        df[x_column],
                        df[column],
                        bottom=bottom_values,
                        label=label,
                        color=color,
                        alpha=0.8,
                        width=bar_width,
                    )
                    bottom_values = bottom_values + df[column].values
                y_values.extend(df[column].dropna().values)
        # Also include the total stack height for axis limits
        if bottom_values is not None:
            y_values.extend(bottom_values)
        return y_values


class ScatterComponent(ChartComponent):
    """Component for rendering scatter plots."""

    def render(self, ax, df, x_column, config, brand_colors):
        y_values = []
        for i, scatter_config in enumerate(config):
            column = scatter_config["column"]
            label = scatter_config.get("label", column)
            color_index = scatter_config.get("color_index", i)
            marker = scatter_config.get("marker", "o")
            size = scatter_config.get("size", 50)
            if column in df.columns:
                color = brand_colors[color_index % len(brand_colors)]
                ax.scatter(
                    df[x_column],
                    df[column],
                    label=label,
                    color=color,
                    marker=marker,
                    s=size,
                    alpha=0.7,
                )
                y_values.extend(df[column].dropna().values)
        return y_values


class ChartStyler:
    """Utility class for consistent chart styling."""

    @staticmethod
    def setup_axes(ax, x_column, y_label, unit=""):
        """Set up axis labels and formatting."""
        ax.set_xlabel(x_column.replace("_", " ").title())
        if y_label:
            ylabel = y_label
        else:
            ylabel = f"Value ({unit})" if unit else "Value"
        ax.set_ylabel(ylabel)

    @staticmethod
    def setup_gridlines(ax, axis="y"):
        """Add gridlines for better readability."""
        ax.grid(True, axis=axis, alpha=0.3, linestyle="-", linewidth=0.5, color="gray")

    @staticmethod
    def setup_y_limits(ax, all_y_values, y_min_config=None, y_max_config=None):
        """Set intelligent Y-axis limits with padding.

        Args:
            ax: Matplotlib axes object
            all_y_values: List of all y-values from the chart data
            y_min_config: Configured minimum y-axis value (None for auto)
            y_max_config: Configured maximum y-axis value (None for auto)
        """
        if not all_y_values:
            return

        data_min = min(all_y_values)
        data_max = max(all_y_values)

        # Determine y_min: use configured value if provided, otherwise auto-calculate
        if y_min_config is not None:
            y_min = y_min_config
        else:
            # Auto-calculate: 0 if all values are non-negative, otherwise 30% below minimum
            if data_min >= 0:
                y_min = 0
            else:
                y_min = data_min * 1.3

        # Determine y_max: use configured value if provided, otherwise auto-calculate
        if y_max_config is not None:
            y_max = y_max_config
        else:
            # Auto-calculate: 30% above maximum, but ensure it's above y_min
            y_max = max(data_max * 1.3, y_min + 0.1)

        # Handle edge case where min and max are the same
        if data_min == data_max and y_min_config is None and y_max_config is None:
            if data_min == 0:
                y_min, y_max = -0.1, 0.1
            else:
                padding = abs(data_min) * 0.1
                y_min = data_min - padding
                y_max = data_max + padding

        # Ensure y_max is always greater than y_min
        if y_max <= y_min:
            y_max = y_min + 0.1

        ax.set_ylim(y_min, y_max)

    @staticmethod
    def setup_legend(ax, has_multiple_series):
        """Set up legend if needed."""
        if has_multiple_series:
            ax.legend()


class ChartBuilder:
    """Builder for creating complex charts with multiple components."""

    def __init__(self, df, brand_colors):
        self.df = df
        self.brand_colors = brand_colors
        self.components = []
        self.x_column = "timestamp"
        self.y_label = None
        self.unit = ""
        self.title = ""
        self.y_min_config = None
        self.y_max_config = None
        # Secondary y-axis configuration
        self.secondary_y_label = None
        self.secondary_unit = ""
        self.secondary_y_min_config = None
        self.secondary_y_max_config = None
        self.has_secondary_axis = False

    def set_x_axis(self, column):
        self.x_column = column
        return self

    def set_y_axis(self, label, unit="", min_val=None, max_val=None):
        self.y_label = label
        self.unit = unit
        self.y_min_config = min_val
        self.y_max_config = max_val
        return self

    def set_secondary_y_axis(self, label, unit="", min_val=None, max_val=None):
        """Set up secondary (right) y-axis configuration."""
        self.secondary_y_label = label
        self.secondary_unit = unit
        self.secondary_y_min_config = min_val
        self.secondary_y_max_config = max_val
        self.has_secondary_axis = True
        return self

    def set_title(self, title):
        self.title = title
        return self

    def add_lines(self, line_configs, axis="primary"):
        """Add line components with axis assignment."""
        self.components.append(("line", LineComponent(), line_configs, axis))
        return self

    def add_bars(self, bar_configs, axis="primary"):
        """Add bar components with axis assignment."""
        self.components.append(("bar", BarComponent(), bar_configs, axis))
        return self

    def add_stacked_bars(self, bar_configs, axis="primary"):
        """Add stacked bar components with axis assignment."""
        self.components.append(
            ("stacked_bar", StackedBarComponent(), bar_configs, axis)
        )
        return self

    def add_scatter(self, scatter_configs, axis="primary"):
        """Add scatter components with axis assignment."""
        self.components.append(("scatter", ScatterComponent(), scatter_configs, axis))
        return self

    def build(self, ax):
        """Build the chart on the given axes."""
        if self.df.empty:
            ax.text(
                0.5,
                0.5,
                "No data available",
                horizontalalignment="center",
                verticalalignment="center",
            )
            return

        # Central datetime conversion if x_column appears to be date strings
        is_datetime = False
        try:
            self.df = self.df.copy()  # Avoid modifying original df
            temp_dates = pd.to_datetime(self.df[self.x_column], errors="coerce")
            if not temp_dates.isnull().all():
                self.df[self.x_column] = temp_dates
                self.df = self.df.sort_values(self.x_column)
                is_datetime = True
        except:
            pass

        # Create secondary axis if needed
        ax2 = None
        if self.has_secondary_axis:
            ax2 = ax.twinx()

        # Separate components by axis assignment
        primary_y_values = []
        secondary_y_values = []
        primary_series_count = 0
        secondary_series_count = 0

        # Render all components on their assigned axes
        for component_data in self.components:
            # Handle both old 3-tuple and new 4-tuple format for backward compatibility
            if len(component_data) == 3:
                component_type, component, config = component_data
                axis_assignment = "primary"
            else:
                component_type, component, config, axis_assignment = component_data

            # Determine which axis to use
            target_ax = (
                ax2 if axis_assignment == "secondary" and ax2 is not None else ax
            )

            y_values = component.render(
                target_ax, self.df, self.x_column, config, self.brand_colors
            )

            if axis_assignment == "secondary" and ax2 is not None:
                secondary_y_values.extend(y_values)
                secondary_series_count += len(config)
            else:
                primary_y_values.extend(y_values)
                primary_series_count += len(config)

        # Apply styling to primary axis
        ChartStyler.setup_axes(ax, self.x_column, self.y_label, self.unit)

        # Apply styling to secondary axis if it exists
        if ax2 is not None and self.secondary_y_label:
            ylabel = self.secondary_y_label
            if self.secondary_unit:
                ylabel = f"{ylabel} ({self.secondary_unit})"
            ax2.set_ylabel(ylabel)

        # Handle datetime formatting
        if is_datetime:
            ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m-%d"))

            # Set explicit X-axis limits to match actual data range with padding for bar visibility
            x_min = self.df[self.x_column].min()
            x_max = self.df[self.x_column].max()

            # Add small padding (half day on each side) to ensure full bars are visible
            padding = pd.Timedelta(hours=12)
            ax.set_xlim(x_min - padding, x_max + padding)

            # Dynamic locator to prevent label overcrowding (40 labels max)
            num_days = (x_max - x_min).days + 1
            interval = max(1, num_days // 40)
            ax.xaxis.set_major_locator(mdates.DayLocator(interval=interval))

        # Setup gridlines (only on primary axis to avoid conflicts)
        ChartStyler.setup_gridlines(ax)

        # Setup y-axis limits
        ChartStyler.setup_y_limits(
            ax, primary_y_values, self.y_min_config, self.y_max_config
        )
        if ax2 is not None and secondary_y_values:
            ChartStyler.setup_y_limits(
                ax2,
                secondary_y_values,
                self.secondary_y_min_config,
                self.secondary_y_max_config,
            )

        # Handle legend for dual axes
        total_series_count = primary_series_count + secondary_series_count
        if total_series_count > 1:
            if ax2 is not None:
                # Combine legends from both axes
                lines1, labels1 = ax.get_legend_handles_labels()
                lines2, labels2 = ax2.get_legend_handles_labels()
                ax.legend(lines1 + lines2, labels1 + labels2, loc="upper left")
            else:
                ChartStyler.setup_legend(ax, total_series_count > 1)

        if self.title:
            ax.set_title(self.title)

        # Rotate x-tick labels for readability (works for both datetime and categorical)
        ax.set_xticklabels(ax.get_xticklabels(), rotation=45, ha="right")


class ChartRegistry:
    """Registry for chart component types."""

    _components = {
        "line": LineComponent,
        "bar": BarComponent,
        "stacked_bars": StackedBarComponent,
        "scatter": ScatterComponent,
    }

    @classmethod
    def get_component(cls, component_type):
        return cls._components.get(component_type)

    @classmethod
    def register_component(cls, name, component_class):
        cls._components[name] = component_class


def create_chart_from_config(
    chart_config: Dict[str, Any], df: pd.DataFrame, brand_colors: List[str], ax
) -> None:
    """
    Create a chart from configuration using the component system.
    Args:
        chart_config: Chart configuration dictionary
        df: DataFrame containing the data
        brand_colors: List of brand color hex codes
        ax: Matplotlib axes to render on
    """
    builder = ChartBuilder(df, brand_colors)
    builder.set_title(chart_config.get("title", ""))

    # Set axes configuration
    x_axis_config = chart_config.get("x_axis", {})
    builder.set_x_axis(x_axis_config.get("column", "timestamp"))

    # Primary y-axis configuration
    y_axis_config = chart_config.get("y_axis", {})
    builder.set_y_axis(
        y_axis_config.get("label", "Value"),
        y_axis_config.get("unit", ""),
        y_axis_config.get("min"),
        y_axis_config.get("max"),
    )

    # Secondary y-axis configuration (if present)
    secondary_y_axis_config = chart_config.get("secondary_y_axis")
    if secondary_y_axis_config:
        builder.set_secondary_y_axis(
            secondary_y_axis_config.get("label", "Secondary Value"),
            secondary_y_axis_config.get("unit", ""),
            secondary_y_axis_config.get("min"),
            secondary_y_axis_config.get("max"),
        )

    # Add components based on configuration
    for component_config in chart_config.get("components", []):
        component_type = component_config["type"]
        data_config = component_config["data"]
        axis_assignment = component_config.get("axis", "primary")

        if component_type == "line":
            builder.add_lines(data_config, axis_assignment)
        elif component_type == "bar":
            builder.add_bars(data_config, axis_assignment)
        elif component_type == "stacked_bars":
            builder.add_stacked_bars(data_config, axis_assignment)
        elif component_type == "scatter":
            builder.add_scatter(data_config, axis_assignment)
        else:
            raise ValueError(f"Unknown component type: {component_type}")

    builder.build(ax)
