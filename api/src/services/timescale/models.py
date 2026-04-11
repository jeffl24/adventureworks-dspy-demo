"""
Pydantic models for TimescaleDB configuration.

These models provide validation and type safety for sensor mappings,
calculated metrics, and overall configuration structure.
"""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, field_validator


class SensorMapping(BaseModel):
    """Represents a sensor mapping from the mapping_config.json file."""

    name: str
    unit: str
    deviceId: str
    tagId: int
    tagPath: str


class CalculatedMetric(BaseModel):
    """Represents a calculated metric configuration."""

    name: str
    type: Literal["col", "agg", "constant", "bin"]
    expression: str
    source_df: Optional[str] = "raw"
    dest_df: Optional[str] = None
    dependencies: Optional[List[str]] = None  # Auto-populated by dependency resolver

    @field_validator("type")
    @classmethod
    def validate_type(cls, v):
        if v not in ["col", "agg", "constant", "bin"]:
            raise ValueError("Invalid computation type")
        return v


class MetricsConfig(BaseModel):
    """Complete configuration containing sensor mappings and calculated metrics."""

    sensor_mappings: List[SensorMapping]
    calculated_metrics: List[CalculatedMetric]
    constants: Dict[str, Any] = {}

    def get_sensor_by_name(self, name: str) -> Optional[SensorMapping]:
        """Find sensor mapping by name."""
        for sensor in self.sensor_mappings:
            if sensor.name == name:
                return sensor
        return None

    def get_metric_by_name(self, name: str) -> Optional[CalculatedMetric]:
        """Find calculated metric by name."""
        for metric in self.calculated_metrics:
            if metric.name == name:
                return metric
        return None

    def get_sensor_names(self) -> List[str]:
        """Get list of all sensor names."""
        return [sensor.name for sensor in self.sensor_mappings]

    def get_metric_names(self) -> List[str]:
        """Get list of all calculated metric names."""
        return [metric.name for metric in self.calculated_metrics]

    def get_all_column_names(self) -> List[str]:
        """Get list of all available column names (sensors + metrics)."""
        return self.get_sensor_names() + self.get_metric_names()
