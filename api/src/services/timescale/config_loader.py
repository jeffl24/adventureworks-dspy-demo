"""
Configuration loader for TimescaleDB sensor mappings and calculated metrics.

This module handles loading and parsing configuration files at application startup,
providing centralized access to sensor mappings and calculated metrics.
"""

import logging
from typing import Optional

from src.utilities.config_loader import load_json_config

from .models import MetricsConfig, SensorMapping, CalculatedMetric

logger = logging.getLogger(__name__)


class ConfigLoader:
    """Centralized configuration loader for TimescaleDB configurations."""

    def __init__(self):
        self.config: Optional[MetricsConfig] = None

    def load_config(
        self,
        mapping_config_path: Optional[str] = None,
        computation_config_path: Optional[str] = None,
    ) -> MetricsConfig:
        """
        Load configuration from JSON files.

        Args:
            mapping_config_path: Path to sensor mapping configuration file
            computation_config_path: Path to computation configuration file

        Returns:
            MetricsConfig: Validated configuration object

        Raises:
            FileNotFoundError: If configuration files are not found
            ValueError: If configuration validation fails or paths not provided
        """
        if not mapping_config_path:
            raise ValueError("mapping_config_path is required")
        if not computation_config_path:
            raise ValueError("computation_config_path is required")

        logger.info("Loading TimescaleDB configuration...")

        # Load sensor mappings
        sensor_mappings = self._load_sensor_mappings(mapping_config_path)
        logger.info(f"Loaded {len(sensor_mappings)} sensor mappings")

        # Load computed metrics and constants
        calculated_metrics, constants = self._load_computation_config(
            computation_config_path
        )
        logger.info(f"Loaded {len(calculated_metrics)} calculated metrics")

        # Create and validate complete configuration
        self.config = MetricsConfig(
            sensor_mappings=sensor_mappings,
            calculated_metrics=calculated_metrics,
            constants=constants,
        )

        logger.info("Configuration loaded and validated successfully")
        return self.config

    def _load_sensor_mappings(self, config_path: str) -> list[SensorMapping]:
        """Load sensor mappings from JSON file or S3."""
        mapping_data = load_json_config(config_path)

        # Convert to SensorMapping objects
        sensor_mappings = []
        for item in mapping_data:
            sensor_mapping = SensorMapping(**item)
            sensor_mappings.append(sensor_mapping)

        return sensor_mappings

    def _load_computation_config(
        self, config_path: str
    ) -> tuple[list[CalculatedMetric], dict]:
        """Load computation configuration from JSON file or S3."""
        config_data = load_json_config(config_path)

        # Extract constants
        constants = config_data.get("constants", {})

        # Extract and convert computations
        calculated_metrics = []
        computations_data = config_data.get("computations", [])

        for comp_data in computations_data:
            calculated_metric = CalculatedMetric(**comp_data)
            calculated_metrics.append(calculated_metric)

        return calculated_metrics, constants

    def get_config(self) -> Optional[MetricsConfig]:
        """Get the loaded configuration."""
        return self.config

    def get_sensor_by_name(self, name: str) -> Optional[SensorMapping]:
        """Find sensor mapping by name."""
        if not self.config:
            raise RuntimeError("Configuration not loaded. Call load_config() first.")
        return self.config.get_sensor_by_name(name)

    def get_metric_by_name(self, name: str) -> Optional[CalculatedMetric]:
        """Find calculated metric by name."""
        if not self.config:
            raise RuntimeError("Configuration not loaded. Call load_config() first.")
        return self.config.get_metric_by_name(name)

    def get_all_sensor_names(self) -> list[str]:
        """Get list of all sensor names."""
        if not self.config:
            raise RuntimeError("Configuration not loaded. Call load_config() first.")
        return self.config.get_sensor_names()

    def get_all_metric_names(self) -> list[str]:
        """Get list of all calculated metric names."""
        if not self.config:
            raise RuntimeError("Configuration not loaded. Call load_config() first.")
        return self.config.get_metric_names()

    def get_all_column_names(self) -> list[str]:
        """Get list of all available column names (sensors + metrics)."""
        if not self.config:
            raise RuntimeError("Configuration not loaded. Call load_config() first.")
        return self.config.get_all_column_names()
