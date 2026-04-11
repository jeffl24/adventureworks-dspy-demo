"""
DataFormatter - Purely functional data formatting for ECharts visualizations.
No LLM calls - uses column names from SQL query results directly.
Generates ECharts-compatible configuration objects.
"""

import re
from typing import List, Any, Dict
from src.agents.my_agent.logger import agent_logger as log


class DataFormatter:
    def __init__(self):
        pass  # No LLM manager needed

    def format_data_for_visualization(self, state: dict) -> dict:
        """Format the data for the chosen visualization type (ECharts format)."""
        log.step_start("format_data_for_visualization", 8)

        visualization = state.get("visualization", "none")
        results = state.get("results", [])
        column_names = state.get("column_names", [])

        log.input("Visualization Type", visualization)
        log.input("Column Names", column_names)
        log.input(
            "Results Sample",
            results[:3] if isinstance(results, list) and len(results) > 3 else results,
        )

        # Handle error case or no visualization needed
        if "error" in state and state.get("error"):
            log.warning("Previous error - skipping visualization formatting")
            log.step_end("format_data_for_visualization")
            return {"formatted_data_for_visualization": None}

        if visualization == "none" or not results or results == "NOT_RELEVANT":
            log.info("No visualization needed")
            log.step_end("format_data_for_visualization")
            return {"formatted_data_for_visualization": None}

        try:
            if visualization == "scatter":
                log.info("Formatting data for ECharts scatter plot")
                result = self._format_scatter_data(results, column_names)
            elif visualization == "bar":
                log.info("Formatting data for ECharts bar chart")
                result = self._format_bar_data(results, column_names)
            elif visualization == "horizontal_bar":
                log.info("Formatting data for ECharts horizontal bar chart")
                result = self._format_horizontal_bar_data(results, column_names)
            elif visualization == "line":
                log.info("Formatting data for ECharts line chart")
                result = self._format_line_data(results, column_names)
            elif visualization == "pie":
                log.info("Formatting data for ECharts pie chart")
                result = self._format_pie_data(results, column_names)
            else:
                log.warning(f"Unknown visualization type: {visualization}")
                result = {"formatted_data_for_visualization": None}

            log.output("Formatted Data", result)
            log.step_end("format_data_for_visualization")
            return result

        except Exception as e:
            log.error(f"Formatting failed: {e}")
            log.step_end("format_data_for_visualization")
            return {"error": str(e), "formatted_data_for_visualization": None}

    def _to_string(self, value) -> str:
        """Convert any value to string, handling datetime objects."""
        if value is None:
            return ""
        return str(value)

    def _to_float(self, value) -> float:
        """Convert value to float, handling various types."""
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            return float(value)
        try:
            return float(value)
        except (TypeError, ValueError):
            raise ValueError(f"Cannot convert {type(value).__name__} to float: {value}")

    def _is_numeric(self, value) -> bool:
        """Check if a value is numeric (int or float)."""
        if isinstance(value, (int, float)):
            return True
        if isinstance(value, str):
            try:
                float(value)
                return True
            except ValueError:
                return False
        return False

    def _is_date_like(self, value) -> bool:
        """Check if a value looks like a date."""
        if hasattr(value, 'strftime'):
            return True
        if isinstance(value, str):
            if re.match(r'^\d{4}-\d{2}-\d{2}', value):
                return True
            if re.match(r'^\d{2}/\d{2}/\d{4}', value):
                return True
        return False

    def _is_categorical_label(self, value) -> bool:
        """Check if a value is a categorical label (non-numeric, non-date string)."""
        if not isinstance(value, str):
            return False
        if self._is_numeric(value):
            return False
        if self._is_date_like(value):
            return False
        return True

    def _analyze_columns(self, results: List, column_names: List[str]) -> Dict:
        """Analyze column types based on sample data."""
        if not results or not results[0]:
            return {"x_col": 0, "y_cols": [], "label_col": -1}

        num_cols = len(results[0])
        analysis = {
            "x_col": 0,
            "y_cols": [],
            "label_col": -1,
            "column_types": []
        }

        for col_idx in range(num_cols):
            sample_values = [row[col_idx] for row in results[:min(5, len(results))]]
            
            if all(self._is_categorical_label(v) for v in sample_values if v is not None):
                col_type = "label"
                unique_count = len(set(self._to_string(v) for v in sample_values))
                if unique_count <= len(results) // 2 or unique_count <= 10:
                    if analysis["label_col"] == -1:
                        analysis["label_col"] = col_idx
            elif all(self._is_date_like(v) for v in sample_values if v is not None):
                col_type = "date"
                analysis["x_col"] = col_idx
            elif all(self._is_numeric(v) for v in sample_values if v is not None):
                col_type = "numeric"
                analysis["y_cols"].append(col_idx)
            else:
                col_type = "mixed"
                if col_idx == 0:
                    analysis["x_col"] = col_idx

            analysis["column_types"].append(col_type)

        if not analysis["y_cols"]:
            analysis["y_cols"] = [i for i in range(num_cols) if i != analysis["x_col"]]

        log.info(f"Column analysis: {analysis}")
        return analysis

    def _format_line_data(self, results: List, column_names: List[str]) -> dict:
        """Format data for ECharts line chart."""
        if isinstance(results, str):
            results = eval(results)

        num_columns = len(results[0])
        log.info(f"Line data has {num_columns} columns, column names: {column_names}")

        analysis = self._analyze_columns(results, column_names)

        if analysis["label_col"] >= 0:
            log.info(f"Using column {analysis['label_col']} as grouping label")
            return self._format_grouped_line_data(results, column_names, analysis)
        else:
            log.info("Formatting as multi-series line chart (no grouping)")
            return self._format_multi_column_line_data(results, column_names, analysis)

    def _format_grouped_line_data(self, results: List, column_names: List[str], analysis: Dict) -> dict:
        """Format line data with categorical grouping for ECharts."""
        label_col = analysis["label_col"]
        other_cols = [i for i in range(len(results[0])) if i != label_col]
        
        if len(other_cols) >= 2:
            x_col = other_cols[0]
            y_col = other_cols[1]
        else:
            x_col = 0 if label_col != 0 else 1
            y_col = 1 if label_col != 1 else 2

        unique_labels = list(set(self._to_string(row[label_col]) for row in results))
        data_by_label = {label: {} for label in unique_labels}
        all_x_values = set()

        for row in results:
            label = self._to_string(row[label_col])
            x_val = self._to_string(row[x_col])
            y_val = self._to_float(row[y_col])
            all_x_values.add(x_val)
            data_by_label[label][x_val] = y_val

        x_values = sorted(list(all_x_values))

        log.info(f"Found {len(unique_labels)} series: {unique_labels}")

        # ECharts format
        series = []
        for label in unique_labels:
            data_points = []
            for x_val in x_values:
                if x_val in data_by_label[label]:
                    data_points.append(data_by_label[label][x_val])
                else:
                    data_points.append(None)
            series.append({
                "name": label,
                "type": "line",
                "data": data_points,
                "smooth": True
            })

        echarts_config = {
            "xAxis": {
                "type": "category",
                "data": x_values,
                "name": column_names[x_col] if x_col < len(column_names) else "X"
            },
            "yAxis": {
                "type": "value",
                "name": column_names[y_col] if y_col < len(column_names) else "Y"
            },
            "series": series,
            "legend": {
                "data": unique_labels
            },
            "tooltip": {
                "trigger": "axis"
            }
        }

        return {"formatted_data_for_visualization": echarts_config}

    def _format_multi_column_line_data(self, results: List, column_names: List[str], analysis: Dict) -> dict:
        """Format multi-column line data for ECharts."""
        x_col = analysis["x_col"]
        y_cols = analysis["y_cols"]

        x_values = [self._to_string(row[x_col]) for row in results]

        series = []
        legend_data = []
        for col_idx in y_cols:
            y_data = [self._to_float(row[col_idx]) for row in results]
            label = column_names[col_idx] if col_idx < len(column_names) else f"Series {col_idx}"
            legend_data.append(label)
            series.append({
                "name": label,
                "type": "line",
                "data": y_data,
                "smooth": True
            })
            log.info(f"Created series '{label}' with {len(y_data)} data points")

        echarts_config = {
            "xAxis": {
                "type": "category",
                "data": x_values,
                "name": column_names[x_col] if x_col < len(column_names) else "X"
            },
            "yAxis": {
                "type": "value"
            },
            "series": series,
            "legend": {
                "data": legend_data
            },
            "tooltip": {
                "trigger": "axis"
            }
        }

        log.info(f"Formatted ECharts line chart with {len(series)} series")
        return {"formatted_data_for_visualization": echarts_config}

    def _format_bar_data(self, results: List, column_names: List[str]) -> dict:
        """Format data for ECharts bar chart."""
        if isinstance(results, str):
            results = eval(results)

        num_columns = len(results[0])
        log.info(f"Bar data has {num_columns} columns, column names: {column_names}")

        analysis = self._analyze_columns(results, column_names)

        if num_columns == 2:
            labels = [self._to_string(row[0]) for row in results]
            data = [self._to_float(row[1]) for row in results]
            series_label = column_names[1] if len(column_names) > 1 else "Value"

            echarts_config = {
                "xAxis": {
                    "type": "category",
                    "data": labels,
                    "name": column_names[0] if column_names else "Category"
                },
                "yAxis": {
                    "type": "value",
                    "name": series_label
                },
                "series": [{
                    "name": series_label,
                    "type": "bar",
                    "data": data
                }],
                "tooltip": {
                    "trigger": "axis"
                }
            }

        elif analysis["label_col"] >= 0:
            return self._format_grouped_bar_data(results, column_names, analysis)
        else:
            labels = [self._to_string(row[0]) for row in results]
            series = []
            legend_data = []
            for col_idx in range(1, num_columns):
                col_data = [self._to_float(row[col_idx]) for row in results]
                col_label = column_names[col_idx] if col_idx < len(column_names) else f"Series {col_idx}"
                legend_data.append(col_label)
                series.append({
                    "name": col_label,
                    "type": "bar",
                    "data": col_data
                })

            echarts_config = {
                "xAxis": {
                    "type": "category",
                    "data": labels,
                    "name": column_names[0] if column_names else "Category"
                },
                "yAxis": {
                    "type": "value"
                },
                "series": series,
                "legend": {
                    "data": legend_data
                },
                "tooltip": {
                    "trigger": "axis"
                }
            }

        return {"formatted_data_for_visualization": echarts_config}

    def _format_grouped_bar_data(self, results: List, column_names: List[str], analysis: Dict) -> dict:
        """Format grouped bar chart data for ECharts."""
        label_col = analysis["label_col"]
        other_cols = [i for i in range(len(results[0])) if i != label_col]
        
        x_col = other_cols[0] if other_cols else 0
        y_col = other_cols[1] if len(other_cols) > 1 else 1

        unique_labels = list(set(self._to_string(row[label_col]) for row in results))
        categories = sorted(list(set(self._to_string(row[x_col]) for row in results)))

        data_by_label = {label: {} for label in unique_labels}
        for row in results:
            label = self._to_string(row[label_col])
            category = self._to_string(row[x_col])
            value = self._to_float(row[y_col])
            data_by_label[label][category] = value

        series = []
        for label in unique_labels:
            data = [data_by_label[label].get(cat, 0) for cat in categories]
            series.append({
                "name": label,
                "type": "bar",
                "data": data
            })

        echarts_config = {
            "xAxis": {
                "type": "category",
                "data": categories
            },
            "yAxis": {
                "type": "value"
            },
            "series": series,
            "legend": {
                "data": unique_labels
            },
            "tooltip": {
                "trigger": "axis"
            }
        }

        return {"formatted_data_for_visualization": echarts_config}

    def _format_horizontal_bar_data(self, results: List, column_names: List[str]) -> dict:
        """Format data for ECharts horizontal bar chart."""
        if isinstance(results, str):
            results = eval(results)

        num_columns = len(results[0])
        log.info(f"Horizontal bar data has {num_columns} columns")

        analysis = self._analyze_columns(results, column_names)

        if num_columns == 2:
            labels = [self._to_string(row[0]) for row in results]
            data = [self._to_float(row[1]) for row in results]
            series_label = column_names[1] if len(column_names) > 1 else "Value"

            echarts_config = {
                "xAxis": {
                    "type": "value",
                    "name": series_label
                },
                "yAxis": {
                    "type": "category",
                    "data": labels,
                    "name": column_names[0] if column_names else "Category"
                },
                "series": [{
                    "name": series_label,
                    "type": "bar",
                    "data": data
                }],
                "tooltip": {
                    "trigger": "axis"
                }
            }
        else:
            labels = [self._to_string(row[0]) for row in results]
            series = []
            legend_data = []
            for col_idx in range(1, num_columns):
                col_data = [self._to_float(row[col_idx]) for row in results]
                col_label = column_names[col_idx] if col_idx < len(column_names) else f"Series {col_idx}"
                legend_data.append(col_label)
                series.append({
                    "name": col_label,
                    "type": "bar",
                    "data": col_data
                })

            echarts_config = {
                "xAxis": {
                    "type": "value"
                },
                "yAxis": {
                    "type": "category",
                    "data": labels
                },
                "series": series,
                "legend": {
                    "data": legend_data
                },
                "tooltip": {
                    "trigger": "axis"
                }
            }

        return {"formatted_data_for_visualization": echarts_config}

    def _format_scatter_data(self, results: List, column_names: List[str]) -> dict:
        """Format data for ECharts scatter plot."""
        if isinstance(results, str):
            results = eval(results)

        log.info(f"Scatter data has {len(results[0])} columns, column names: {column_names}")

        analysis = self._analyze_columns(results, column_names)

        if len(results[0]) == 2:
            data = [[self._to_float(row[0]), self._to_float(row[1])] for row in results]
            x_name = column_names[0] if len(column_names) > 0 else "X"
            y_name = column_names[1] if len(column_names) > 1 else "Y"

            echarts_config = {
                "xAxis": {
                    "type": "value",
                    "name": x_name
                },
                "yAxis": {
                    "type": "value",
                    "name": y_name
                },
                "series": [{
                    "name": f"{x_name} vs {y_name}",
                    "type": "scatter",
                    "data": data,
                    "symbolSize": 10
                }],
                "tooltip": {
                    "trigger": "item"
                }
            }

        elif analysis["label_col"] >= 0:
            label_col = analysis["label_col"]
            other_cols = [i for i in range(len(results[0])) if i != label_col]
            x_col = other_cols[0] if other_cols else 0
            y_col = other_cols[1] if len(other_cols) > 1 else 1

            entities = {}
            for row in results:
                label = self._to_string(row[label_col])
                if label not in entities:
                    entities[label] = []
                entities[label].append([self._to_float(row[x_col]), self._to_float(row[y_col])])

            series = []
            legend_data = list(entities.keys())
            for label, data in entities.items():
                series.append({
                    "name": label,
                    "type": "scatter",
                    "data": data,
                    "symbolSize": 10
                })

            x_name = column_names[x_col] if x_col < len(column_names) else "X"
            y_name = column_names[y_col] if y_col < len(column_names) else "Y"

            echarts_config = {
                "xAxis": {
                    "type": "value",
                    "name": x_name
                },
                "yAxis": {
                    "type": "value",
                    "name": y_name
                },
                "series": series,
                "legend": {
                    "data": legend_data
                },
                "tooltip": {
                    "trigger": "item"
                }
            }
        else:
            y_cols = analysis["y_cols"]
            if len(y_cols) >= 2:
                x_col, y_col = y_cols[0], y_cols[1]
            else:
                x_col, y_col = 0, 1

            data = [[self._to_float(row[x_col]), self._to_float(row[y_col])] for row in results]
            x_name = column_names[x_col] if x_col < len(column_names) else "X"
            y_name = column_names[y_col] if y_col < len(column_names) else "Y"

            echarts_config = {
                "xAxis": {
                    "type": "value",
                    "name": x_name
                },
                "yAxis": {
                    "type": "value",
                    "name": y_name
                },
                "series": [{
                    "name": f"{x_name} vs {y_name}",
                    "type": "scatter",
                    "data": data,
                    "symbolSize": 10
                }],
                "tooltip": {
                    "trigger": "item"
                }
            }

        return {"formatted_data_for_visualization": echarts_config}

    def _format_pie_data(self, results: List, column_names: List[str]) -> dict:
        """Format data for ECharts pie chart."""
        if isinstance(results, str):
            results = eval(results)

        log.info(f"Pie data has {len(results[0])} columns, column names: {column_names}")

        # Pie chart expects [label, value] format
        data = []
        for row in results:
            label = self._to_string(row[0])
            value = self._to_float(row[1]) if len(row) > 1 else self._to_float(row[0])
            data.append({
                "name": label,
                "value": value
            })

        legend_data = [item["name"] for item in data]

        echarts_config = {
            "series": [{
                "name": column_names[1] if len(column_names) > 1 else "Value",
                "type": "pie",
                "radius": ["40%", "70%"],
                "data": data,
                "emphasis": {
                    "itemStyle": {
                        "shadowBlur": 10,
                        "shadowOffsetX": 0,
                        "shadowColor": "rgba(0, 0, 0, 0.5)"
                    }
                }
            }],
            "legend": {
                "orient": "vertical",
                "left": "left",
                "data": legend_data
            },
            "tooltip": {
                "trigger": "item",
                "formatter": "{a} <br/>{b}: {c} ({d}%)"
            }
        }

        return {"formatted_data_for_visualization": echarts_config}
