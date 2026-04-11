"""
Selective data loading service for TimescaleDB.

This service loads minimal required sensors and computes requested metrics on demand,
optimizing performance by avoiding unnecessary data loading and computation.
"""

import logging
import pandas as pd
from typing import Dict, List, Set, Any, Optional, Union
from datetime import datetime, date
from pathlib import Path
from dateutil.relativedelta import relativedelta
from sqlalchemy import create_engine, text
import asyncio

from .models import MetricsConfig, SensorMapping
from .config_loader import ConfigLoader
from .dependency_resolver import DependencyResolver

from src.app_config.environment import (
    REPORT_CONFIG_PATH,
    REPORT_MAPPING_CONFIG_PATH,
)
from src.utilities.timescale_loader import load_data
from src.utilities.computation_sandbox import Sandbox
from src.utilities.computation_sandbox import RestrictedSeries
from src.report.report import filter_by_current_month

logger = logging.getLogger(__name__)


class MetricService:
    """Service for loading minimal sensor data and computing metrics on demand."""

    def __init__(
        self,
        db_url: str,
        config_loader: Optional[ConfigLoader] = None,
        dependency_resolver: Optional[DependencyResolver] = None,
    ):
        self.db_url = db_url

        # Use provided config_loader or create default one
        if config_loader is None:
            self.config_loader = ConfigLoader()
            self.config_loader.load_config(
                mapping_config_path=REPORT_MAPPING_CONFIG_PATH,
                computation_config_path=REPORT_CONFIG_PATH,
            )
        else:
            self.config_loader = config_loader

        self.dependency_resolver = dependency_resolver or DependencyResolver(
            self.config_loader.get_config()
        )

    def load_data(self, requested_metrics: List[str], month: datetime) -> pd.DataFrame:
        """
        Load only sensors needed to compute requested metrics.

        Args:
            requested_metrics: List of metric names to compute
            month: Datetime (month)
            batch_size: Batch size for database queries

        Returns:
            DataFrame with sensor data for required sensors only

        Raises:
            ValueError: If requested metrics don't exist or have invalid dependencies
        """
        logger.info(f"Loading minimal data for metrics: {requested_metrics}")

        # Use dependency resolver to find required sensors
        required_sensors, computation_order = (
            self.dependency_resolver.resolve_dependencies(requested_metrics)
        )

        logger.info(
            f"Resolved {len(required_sensors)} required sensors: {list(required_sensors)[:5]}..."
        )

        if not required_sensors:
            logger.warning("No sensors required for requested metrics")
            return pd.DataFrame(columns=["timestamp"])

        # Get sensor mappings for required sensors
        config = self.config_loader.get_config()
        if not config:
            raise ValueError("Configuration not loaded")

        sensor_mappings = []

        for sensor_name in required_sensors:
            sensor_mapping = config.get_sensor_by_name(sensor_name)
            if sensor_mapping:
                sensor_mappings.append(sensor_mapping.model_dump())
            else:
                logger.warning(f"Sensor mapping not found for: {sensor_name}")

        if not sensor_mappings:
            raise ValueError(f"No valid sensor mappings found for: {required_sensors}")

        # Load data using existing loader with minimal sensor set
        df = self._load_sensor_data(sensor_mappings, month, 10)

        logger.info(f"Loaded data shape: {df.shape}")
        return df

    def _load_sensor_data(
        self, sensor_mappings: List[Dict], month: datetime, batch_size: int
    ) -> pd.DataFrame:
        """Load sensor data using the existing loader infrastructure."""

        # Load data using existing loader
        df = load_data(sensor_mappings, month, self.db_url, batch_size)

        # Convert hour index to timestamp column if needed
        if "timestamp" not in df.columns:
            df.reset_index(inplace=True)
            if "hour" in df.columns:
                df.rename(columns={"hour": "timestamp"}, inplace=True)

        # Handle timezone conversion
        try:
            if hasattr(df["timestamp"], "dt") and df["timestamp"].dt.tz is not None:
                df["timestamp"] = df["timestamp"].dt.tz_convert(None)
        except (AttributeError, TypeError):
            pass

        # Only sort if we have data and timestamp column exists
        if not df.empty and "timestamp" in df.columns:
            return df.sort_values("timestamp")
        else:
            return pd.DataFrame(columns=["timestamp"])

    def compute_metrics(
        self,
        df: pd.DataFrame,
        requested_metrics: List[str],
        month: datetime,
    ) -> Dict[str, Any]:
        """
        Compute requested metrics from loaded sensor data.

        Args:
            df: DataFrame with sensor data
            requested_metrics: List of metric names to compute
            month: Datetime for context

        Returns:
            Dictionary with:
            - scalars: Dict mapping metric names to computed scalar values
            - dataframes: Dict mapping dataframe names to computed DataFrames

        Raises:
            ValueError: If computation fails or dependencies are missing
        """
        logger.info(f"Computing metrics: {requested_metrics}")

        # Get computation order from dependency resolver
        _, computation_order = self.dependency_resolver.resolve_dependencies(
            requested_metrics
        )

        # Get configuration
        config = self.config_loader.get_config()
        if not config:
            raise ValueError("Configuration not loaded")

        # Initialize results and working dataframes
        results = {}
        dataframes = {"raw": df.copy()}

        # Initialize other dataframes as empty if needed
        for metric in config.calculated_metrics:
            if metric.dest_df and metric.dest_df not in dataframes:
                dataframes[metric.dest_df] = pd.DataFrame(columns=["timestamp"])

        # Set up parameters for sandbox execution
        days_in_month = pd.Timestamp(month).days_in_month

        params = {
            "report_date": month.strftime("%Y-%m"),
            "days_in_month": days_in_month,
        }

        # Compute metrics in dependency order (including intermediate dependencies)
        for metric_name in computation_order:
            metric = config.get_metric_by_name(metric_name)
            if not metric:
                logger.warning(f"Metric definition not found: {metric_name}")
                continue

            try:
                result = self._compute_single_metric(
                    metric, dataframes, config.constants, params
                )

                # Only include explicitly requested metrics in results
                if metric_name in requested_metrics:
                    results[metric_name] = result

                logger.debug(f"Computed {metric_name}: {result}")

            except Exception as e:
                logger.error(f"Failed to compute metric {metric_name}: {e}")
                raise ValueError(f"Computation failed for {metric_name}: {e}")

        logger.info(f"Successfully computed {len(results)} metrics")
        return {"scalars": results, "dataframes": dataframes}

    def _compute_single_metric(
        self,
        metric,
        dataframes: Dict[str, pd.DataFrame],
        constants: Dict[str, Any],
        params: Dict[str, Any],
    ) -> Any:
        """Compute a single metric using the sandbox system."""
        # Determine source dataframe
        source_df_name = metric.source_df or "raw"

        if source_df_name not in dataframes:
            logger.warning(f"Source dataframe '{source_df_name}' not found, using raw")
            source_df_name = "raw"

        source_df = dataframes[source_df_name]

        # For aggregate/constant computations, filter to current month if report_date provided
        if metric.type in ["agg", "constant"] and params.get("report_date"):

            source_df = filter_by_current_month(source_df, params["report_date"])

        # Create sandbox and execute computation
        sandbox = Sandbox(df=source_df, constants=constants, params=params)
        result = sandbox.execute(metric.expression)

        # Handle different metric types
        if metric.type == "col":

            if isinstance(result, RestrictedSeries):
                dataframes[source_df_name][metric.name] = result._series
            else:
                dataframes[source_df_name][metric.name] = result
            return f"Added column {metric.name} to {source_df_name} dataframe"

        elif metric.type == "bin":
            # Bin computations: transfer data between dataframes
            dest_df_name = metric.dest_df
            if not dest_df_name:
                raise ValueError(f"Bin computation {metric.name} missing dest_df")

            if isinstance(result, RestrictedSeries):
                result_series = result._series
            else:
                result_series = result

            # Add to destination dataframe
            if len(dataframes[dest_df_name]) == 0:
                # Create new dataframe
                if hasattr(result_series, "index") and len(result_series) > 0:
                    timestamps = pd.to_datetime(result_series.index)
                    dataframes[dest_df_name] = pd.DataFrame(
                        {
                            "timestamp": timestamps,
                            metric.name: result_series.values,
                        }
                    )
                else:
                    dataframes[dest_df_name] = pd.DataFrame(
                        {
                            "timestamp": pd.Series(dtype="datetime64[ns]"),
                            metric.name: pd.Series(dtype="float64"),
                        }
                    )
            else:
                # Merge with existing dataframe
                if hasattr(result_series, "index") and len(result_series) > 0:
                    temp_df = pd.DataFrame(
                        {
                            "timestamp": pd.to_datetime(result_series.index),
                            metric.name: result_series.values,
                        }
                    )
                    dataframes[dest_df_name] = (
                        dataframes[dest_df_name]
                        .merge(temp_df, on="timestamp", how="outer")
                        .sort_values("timestamp")
                    )

            return f"Added {metric.name} to {dest_df_name} dataframe"

        else:
            # Aggregate/constant computations: return scalar value
            return result

    def get_available_items(self) -> Dict[str, List[str]]:
        """Get all available sensors and calculated metrics."""
        config = self.config_loader.get_config()
        if not config:
            raise ValueError("Configuration not loaded")

        sensors = [sensor.name for sensor in config.sensor_mappings]
        metrics = [metric.name for metric in config.calculated_metrics]

        return {"sensors": sensors, "metrics": metrics}

    def validate_items(self, items: List[str]) -> Dict[str, List[str]]:
        """Validate a list of sensor/metric names and categorize them."""
        config = self.config_loader.get_config()
        if not config:
            raise ValueError("Configuration not loaded")

        available = self.get_available_items()
        all_sensors = set(available["sensors"])
        all_metrics = set(available["metrics"])

        valid_sensors = []
        valid_metrics = []
        invalid_items = []

        for item in items:
            if item in all_sensors:
                valid_sensors.append(item)
            elif item in all_metrics:
                valid_metrics.append(item)
            else:
                invalid_items.append(item)

        return {
            "valid": valid_sensors + valid_metrics,
            "invalid": invalid_items,
            "sensors": valid_sensors,
            "metrics": valid_metrics,
        }

    def get_item_info(self, item_name: str) -> Optional[Dict[str, Any]]:
        """Get detailed information about a sensor or metric."""
        config = self.config_loader.get_config()
        if not config:
            raise ValueError("Configuration not loaded")

        # Check if it's a sensor
        sensor = config.get_sensor_by_name(item_name)
        if sensor:
            return {
                "name": sensor.name,
                "type": "sensor",
                "tagId": sensor.tagId,
                "unit": sensor.unit,
                "deviceId": sensor.deviceId,
                "tagPath": sensor.tagPath,
            }

        # Check if it's a calculated metric
        metric = config.get_metric_by_name(item_name)
        if metric:
            dependencies = self.dependency_resolver.get_metric_dependencies(item_name)
            required_sensors, computation_order = (
                self.dependency_resolver.resolve_dependencies([item_name])
            )

            return {
                "name": metric.name,
                "type": "metric",
                "expression": metric.expression,
                "metric_type": metric.type,
                "source_df": metric.source_df,
                "dest_df": metric.dest_df,
                "dependencies": list(dependencies),
                "required_sensors": list(required_sensors),
                "computation_order": computation_order,
            }

        return None

    def get_data(self, items: List[str], month: datetime) -> Dict[str, Any]:
        """
        Main unified API to get data for sensors and/or metrics for a specific month.

        Args:
            items: List of sensor names and/or metric names
            month: datetime object representing the month to load data for

        Returns:
            Dictionary with:
            - data: Dict mapping item names to their values/series
            - metadata: Information about what was loaded and computed
        """
        logger.info(
            f"Getting data for items: {items}, month: {month.strftime('%Y-%m')}"
        )

        # Validate items
        validation = self.validate_items(items)
        if validation["invalid"]:
            logger.warning(f"Invalid items requested: {validation['invalid']}")

        valid_items = validation["valid"]
        if not valid_items:
            return {
                "data": {},
                "metadata": {
                    "month": month.strftime("%Y-%m"),
                    "requested_items": items,
                    "invalid_items": validation["invalid"],
                    "loaded_sensors": [],
                    "computed_metrics": [],
                },
            }

        requested_sensors = validation["sensors"]
        requested_metrics = validation["metrics"]

        # Load sensor data (both direct sensors and sensors needed for metrics)
        all_requested_items = requested_sensors + requested_metrics
        df = self.load_data(requested_metrics=all_requested_items, month=month)

        # Prepare result data
        result_data = {}

        # Add requested sensor data to results
        for sensor_name in requested_sensors:
            if sensor_name in df.columns:
                result_data[sensor_name] = df[sensor_name]
            else:
                logger.warning(f"Sensor data not found: {sensor_name}")

        # Compute requested metrics
        computed_result = {}
        if requested_metrics:
            computed_result = self.compute_metrics(
                df=df, requested_metrics=requested_metrics, month=month
            )
            result_data.update(computed_result["scalars"])

        # Get loaded sensor info
        loaded_sensors = [col for col in df.columns if col != "timestamp"]

        return {
            "data": result_data,
            "metadata": {
                "month": month.strftime("%Y-%m"),
                "requested_items": items,
                "invalid_items": validation["invalid"],
                "loaded_sensors": loaded_sensors,
                "computed_metrics": list(computed_result.get("scalars", {}).keys()),
                "data_shape": df.shape if not df.empty else (0, 0),
            },
        }

    # Month availability methods
    def get_available_months(self, use_cache: bool = True) -> List[str]:
        """
        Get list of months available for report generation.

        A month is available if:
        1. It has a corresponding TimescaleDB table
        2. There is at least one month of trailing data before it

        Args:
            use_cache: Whether to use cached results (for future caching implementation)

        Returns:
            List of month strings in "YYYY-MM" format, sorted chronologically
        """
        try:
            # Get available data months by checking table existence
            data_months = self._get_data_months()

            # Apply "one month trailing data" rule
            available_months = self._apply_trailing_data_rule(data_months)

            logger.info(f"Found {len(available_months)} available months for reports")
            return sorted(available_months)

        except Exception as e:
            logger.error(f"Error fetching available months: {e}")
            return []

    def _get_data_months(self) -> List[str]:
        """Get months for which we have data by checking table existence."""
        try:
            engine = create_engine(self.db_url)

            # Query for tables that match the TimescaleDB monthly pattern
            # Using the same pattern as timescale_loader.py: sqlt_data_1_YYYY_MM
            query = """
            SELECT tablename 
            FROM pg_tables 
            WHERE schemaname = 'public' 
            AND tablename ~ '^sqlt_data_1_[0-9]{4}_[0-9]{2}$'
            ORDER BY tablename;
            """

            with engine.connect() as conn:
                result = conn.execute(text(query))
                table_names = [row[0] for row in result]

            logger.debug(f"Found {len(table_names)} monthly data tables")

            # Extract months from table names
            # Expected format: sqlt_data_1_YYYY_MM
            months = []
            for table_name in table_names:
                try:
                    # Extract YYYY_MM from sqlt_data_1_YYYY_MM
                    parts = table_name.split("_")
                    if len(parts) >= 4:
                        year = parts[3]  # sqlt_data_1_YYYY_MM -> parts[3] = YYYY
                        month = parts[4]  # sqlt_data_1_YYYY_MM -> parts[4] = MM
                        month_str = f"{year}-{month}"

                        # Validate format
                        datetime.strptime(month_str, "%Y-%m")
                        months.append(month_str)

                except (ValueError, IndexError):
                    logger.warning(f"Invalid table name format: {table_name}")
                    continue

            return months

        except Exception as e:
            logger.error(f"Error querying data months: {e}")
            return []

    def _apply_trailing_data_rule(self, months: List[str]) -> List[str]:
        """
        Apply the "one month trailing data" rule.

        For a month to be available for reporting, there must be data for that month
        AND the previous month. For example, if we have July and August data,
        then August is reportable (has July as trailing data), but July is not
        reportable (missing June as trailing data).

        Args:
            months: List of available data months in "YYYY-MM" format

        Returns:
            List of months available for reporting
        """
        if not months:
            return []

        # Sort months chronologically
        sorted_months = sorted(months)
        months_set = set(sorted_months)

        # Find the latest available data month
        latest_data_month = sorted_months[-1]

        available_months = []

        # Check each month to see if it has the required previous month
        for month_str in sorted_months:
            try:
                current_date = datetime.strptime(month_str, "%Y-%m").date()
                previous_date = current_date - relativedelta(months=1)
                previous_month_str = previous_date.strftime("%Y-%m")

                # If the previous month has data, this month is reportable
                if previous_month_str in months_set:
                    available_months.append(month_str)

            except ValueError:
                logger.warning(f"Invalid month format: {month_str}")
                continue

        logger.debug(f"Latest data month: {latest_data_month}")
        logger.debug(f"Available reportable months: {len(available_months)}")
        logger.debug(f"Reportable months: {available_months}")

        return available_months

    def is_month_available(self, month: str) -> bool:
        """
        Check if a specific month is available for reporting.

        Args:
            month: Month string in "YYYY-MM" format

        Returns:
            True if month is available for reporting
        """
        try:
            # Validate month format
            datetime.strptime(month, "%Y-%m")
        except ValueError:
            logger.warning(f"Invalid month format: {month}")
            return False

        available_months = self.get_available_months()
        return month in available_months

    def get_latest_data_month(self) -> str:
        """
        Get the latest month for which we have data.

        Returns:
            Month string in "YYYY-MM" format, or empty string if no data
        """
        try:
            data_months = self._get_data_months()
            if data_months:
                return sorted(data_months)[-1]
            return ""
        except Exception as e:
            logger.error(f"Error fetching latest data month: {e}")
            return ""

    # Legacy methods for backward compatibility
    def get_available_metrics(self) -> List[str]:
        """Get list of all available calculated metrics (legacy method)."""
        return self.get_available_items()["metrics"]

    def get_metric_info(self, metric_name: str) -> Optional[Dict[str, Any]]:
        """Get information about a specific metric (legacy method)."""
        info = self.get_item_info(metric_name)
        if info and info["type"] == "metric":
            # Convert to legacy format
            return {
                "name": info["name"],
                "type": info["metric_type"],
                "expression": info["expression"],
                "source_df": info["source_df"],
                "dest_df": info["dest_df"],
                "direct_dependencies": info["dependencies"],
                "required_sensors": info["required_sensors"],
                "computation_order": info["computation_order"],
            }
        return None
