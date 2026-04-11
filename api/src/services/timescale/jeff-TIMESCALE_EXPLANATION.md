# TimescaleDB Services - Complete Beginner's Guide

## Overview

The `api/src/services/timescale` folder contains a sophisticated system for working with **TimescaleDB**, a specialized database designed for time-series data (data that changes over time, like sensor readings).

**What this system does**:
1. **Loads** sensor data from TimescaleDB efficiently
2. **Computes** derived metrics (calculated values) from sensor data
3. **Optimizes** performance by only loading necessary data
4. **Manages** complex dependencies between metrics

**Real-world analogy**: Imagine a smart factory with hundreds of sensors (temperature, pressure, flow rates). This system:
- Knows which sensors to read
- Calculates higher-level metrics (e.g., "efficiency" from multiple sensor readings)
- Figures out the order to calculate things (some metrics depend on others)
- Only loads what's needed (don't load all 500 sensors if you only need 10!)

---

## Table of Contents

1. [models.py](#1-modelspy) - Data structures and validation
2. [config_loader.py](#2-config_loaderpy) - Loading configuration files
3. [dependency_resolver.py](#3-dependency_resolverpy) - Dependency analysis
4. [metric_service.py](#4-metric_servicepy) - Main service interface
5. [__init__.py](#5-__init__py) - Package initialization
6. [How Everything Works Together](#how-everything-works-together)

---

## 1. models.py

### What Does This Module Do?

This module defines **data models** using **Pydantic**, which provides automatic validation and type checking for data structures.

**Real-world analogy**: Think of these as blueprints or forms. Just like a job application form ensures you provide all required fields (name, email, etc.) in the right format, these models ensure configuration data is valid.

---

### Imports Explained

```python
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, field_validator
```

- **`typing`**: Python's built-in type hints
- **`pydantic`**: Library for data validation and settings management
  - **`BaseModel`**: Base class for creating validated data models
  - **`field_validator`**: Decorator for custom field validation

---

### Class: SensorMapping

```python
class SensorMapping(BaseModel):
    """Represents a sensor mapping from the mapping_config.json file."""

    name: str
    unit: str
    deviceId: str
    tagId: int
    tagPath: str
```

**What it is**: A model representing a physical sensor in the system.

**Fields explained**:
- **`name`**: Human-readable name (e.g., "Feed_Pressure")
- **`unit`**: Measurement unit (e.g., "PSI", "°C", "GPM")
- **`deviceId`**: ID of the device/equipment (e.g., "RO_Unit_1")
- **`tagId`**: Numeric ID in the database (e.g., 12345)
- **`tagPath`**: Full path to the sensor in the system hierarchy

**Example**:
```python
sensor = SensorMapping(
    name="Feed_Pressure",
    unit="PSI",
    deviceId="RO_Unit_1",
    tagId=12345,
    tagPath="Plant/RO_Unit_1/Feed_Pressure"
)
```

**Why Pydantic?**
```python
# This would raise a validation error:
bad_sensor = SensorMapping(
    name="Feed_Pressure",
    unit="PSI",
    deviceId="RO_Unit_1",
    tagId="not_a_number",  # ❌ Should be int!
    tagPath="Plant/RO_Unit_1/Feed_Pressure"
)
# ValidationError: tagId must be an integer
```

---

### Class: CalculatedMetric

```python
class CalculatedMetric(BaseModel):
    """Represents a calculated metric configuration."""

    name: str
    type: Literal["col", "agg", "constant", "bin"]
    expression: str
    source_df: Optional[str] = "raw"
    dest_df: Optional[str] = None
    dependencies: Optional[List[str]] = None
```

**What it is**: A model representing a metric that's **calculated** from other data (not directly measured by a sensor).

**Fields explained**:

1. **`name`**: Metric name (e.g., "RO_Recovery_Rate")

2. **`type`**: Type of calculation (must be one of four types):
   - **`"col"`**: Creates a new column in a dataframe
   - **`"agg"`**: Aggregates data into a single value (e.g., average)
   - **`"constant"`**: A constant value for the report
   - **`"bin"`**: Bins data into time intervals (e.g., daily averages)

3. **`expression`**: Python expression to compute the metric
   - Example: `"df['Feed_Flow'] / df['Permeate_Flow']"`

4. **`source_df`**: Which dataframe to read from (default: "raw")
   - "raw" = original sensor data
   - Can reference other processed dataframes

5. **`dest_df`**: Which dataframe to write results to (for "bin" type)

6. **`dependencies`**: List of metrics/sensors this depends on (auto-populated)

**Example**:
```python
metric = CalculatedMetric(
    name="RO_Recovery_Rate",
    type="col",
    expression="df['Permeate_Flow'] / df['Feed_Flow'] * 100",
    source_df="raw",
    dest_df=None,
    dependencies=["Permeate_Flow", "Feed_Flow"]
)
```

**Validation Example**:

```python
@field_validator("type")
@classmethod
def validate_type(cls, v):
    if v not in ["col", "agg", "constant", "bin"]:
        raise ValueError("Invalid computation type")
    return v
```

This validator ensures `type` is always one of the four allowed values:
```python
# ✅ Valid
metric1 = CalculatedMetric(name="test", type="col", expression="df['A']")

# ❌ Invalid - raises ValidationError
metric2 = CalculatedMetric(name="test", type="invalid", expression="df['A']")
```

---

### Class: MetricsConfig

```python
class MetricsConfig(BaseModel):
    """Complete configuration containing sensor mappings and calculated metrics."""

    sensor_mappings: List[SensorMapping]
    calculated_metrics: List[CalculatedMetric]
    constants: Dict[str, Any] = {}
```

**What it is**: The **complete configuration** for the entire metrics system.

**Fields explained**:
- **`sensor_mappings`**: List of all available sensors
- **`calculated_metrics`**: List of all calculated metrics
- **`constants`**: Dictionary of constant values (e.g., `{"max_pressure": 150}`)

**Example**:
```python
config = MetricsConfig(
    sensor_mappings=[sensor1, sensor2, sensor3],
    calculated_metrics=[metric1, metric2],
    constants={"days_in_month": 30, "target_recovery": 75}
)
```

---

#### Method: `get_sensor_by_name()`

```python
def get_sensor_by_name(self, name: str) -> Optional[SensorMapping]:
    """Find sensor mapping by name."""
    for sensor in self.sensor_mappings:
        if sensor.name == name:
            return sensor
    return None
```

**What it does**: Searches for a sensor by name (case-sensitive).

**Example**:
```python
config = MetricsConfig(sensor_mappings=[...], ...)
sensor = config.get_sensor_by_name("Feed_Pressure")
if sensor:
    print(f"Found sensor: {sensor.name}, unit: {sensor.unit}")
else:
    print("Sensor not found")
```

**Returns**:
- The `SensorMapping` object if found
- `None` if not found

---

#### Method: `get_metric_by_name()`

```python
def get_metric_by_name(self, name: str) -> Optional[CalculatedMetric]:
    """Find calculated metric by name."""
    for metric in self.calculated_metrics:
        if metric.name == name:
            return metric
    return None
```

**What it does**: Searches for a calculated metric by name.

**Usage**: Same pattern as `get_sensor_by_name()`, but for metrics.

---

#### Method: `get_sensor_names()`

```python
def get_sensor_names(self) -> List[str]:
    """Get list of all sensor names."""
    return [sensor.name for sensor in self.sensor_mappings]
```

**What it does**: Returns a list of all sensor names.

**Example**:
```python
names = config.get_sensor_names()
# Result: ["Feed_Pressure", "Permeate_Flow", "Feed_Flow", ...]
```

**List comprehension explained**:
```python
# This is shorthand for:
result = []
for sensor in self.sensor_mappings:
    result.append(sensor.name)
return result
```

---

#### Method: `get_metric_names()`

```python
def get_metric_names(self) -> List[str]:
    """Get list of all calculated metric names."""
    return [metric.name for metric in self.calculated_metrics]
```

**What it does**: Returns a list of all metric names.

---

#### Method: `get_all_column_names()`

```python
def get_all_column_names(self) -> List[str]:
    """Get list of all available column names (sensors + metrics)."""
    return self.get_sensor_names() + self.get_metric_names()
```

**What it does**: Returns ALL available column names (both sensors and metrics combined).

**Example**:
```python
columns = config.get_all_column_names()
# Result: ["Feed_Pressure", "Permeate_Flow", "RO_Recovery_Rate", ...]
#          ^^^^^^^^^^^^^^^^  ^^^^^^^^^^^^^^  ^^^^^^^^^^^^^^^^^^
#          Sensor            Sensor          Calculated Metric
```

---

## 2. config_loader.py

### What Does This Module Do?

This module loads configuration from **JSON files** and converts them into validated Python objects.

**Real-world analogy**: Like importing a spreadsheet into a database - it reads the raw data and converts it into structured, validated objects you can use in your code.

---

### Imports Explained

```python
import json
import logging
from pathlib import Path
from typing import Optional

from .models import MetricsConfig, SensorMapping, CalculatedMetric
```

- **`json`**: Read/write JSON files
- **`logging`**: Log information about loading process
- **`pathlib.Path`**: Modern way to work with file paths
- **Models**: Import the data models we defined in models.py

---

### Class: ConfigLoader

```python
class ConfigLoader:
    """Centralized configuration loader for TimescaleDB configurations."""

    def __init__(self):
        self.config: Optional[MetricsConfig] = None
```

**What it is**: A service that loads and manages configuration.

**Initialization**:
- `self.config` starts as `None`
- After calling `load_config()`, it contains the full `MetricsConfig` object

---

#### Method: `load_config()`

```python
def load_config(
    self,
    mapping_config_path: Optional[str] = None,
    computation_config_path: Optional[str] = None,
) -> MetricsConfig:
```

**What it does**: Main method that orchestrates loading all configuration.

**Parameters**:
- **`mapping_config_path`**: Path to sensor mappings JSON file
- **`computation_config_path`**: Path to computed metrics JSON file

**Returns**: Validated `MetricsConfig` object

**Step-by-step flow**:

```
1. Validate that both paths are provided
   ↓
2. Load sensor mappings from JSON file
   ↓
3. Load calculated metrics and constants from JSON file
   ↓
4. Create MetricsConfig object
   ↓
5. Validate the complete configuration
   ↓
6. Return the validated config
```

**Example usage**:
```python
loader = ConfigLoader()
config = loader.load_config(
    mapping_config_path="config/sensor_mappings.json",
    computation_config_path="config/computations.json"
)
# Now config contains all sensors, metrics, and constants
```

**Error handling**:
```python
if not mapping_config_path:
    raise ValueError("mapping_config_path is required")
if not computation_config_path:
    raise ValueError("computation_config_path is required")
```

---

#### Method: `_load_sensor_mappings()`

```python
def _load_sensor_mappings(self, config_path: str) -> list[SensorMapping]:
    """Load sensor mappings from JSON file."""
```

**What it does**: Reads sensor configuration from JSON and converts to Python objects.

**Step-by-step**:

1. **Check if file exists**:
```python
config_file = Path(config_path)
if not config_file.exists():
    raise FileNotFoundError(f"Sensor mapping config file not found: {config_path}")
```

2. **Read JSON file**:
```python
with open(config_file, "r") as f:
    mapping_data = json.load(f)
```

3. **Convert to SensorMapping objects**:
```python
sensor_mappings = []
for item in mapping_data:
    sensor_mapping = SensorMapping(**item)  # ** unpacks dictionary
    sensor_mappings.append(sensor_mapping)
```

**JSON file example**:
```json
[
  {
    "name": "Feed_Pressure",
    "unit": "PSI",
    "deviceId": "RO_Unit_1",
    "tagId": 12345,
    "tagPath": "Plant/RO_Unit_1/Feed_Pressure"
  },
  {
    "name": "Permeate_Flow",
    "unit": "GPM",
    "deviceId": "RO_Unit_1",
    "tagId": 12346,
    "tagPath": "Plant/RO_Unit_1/Permeate_Flow"
  }
]
```

**Dictionary unpacking explained**:
```python
item = {
    "name": "Feed_Pressure",
    "unit": "PSI",
    "deviceId": "RO_Unit_1",
    "tagId": 12345,
    "tagPath": "Plant/RO_Unit_1/Feed_Pressure"
}

# These are equivalent:
sensor = SensorMapping(**item)
sensor = SensorMapping(
    name=item["name"],
    unit=item["unit"],
    deviceId=item["deviceId"],
    tagId=item["tagId"],
    tagPath=item["tagPath"]
)
```

---

#### Method: `_load_computation_config()`

```python
def _load_computation_config(
    self, config_path: str
) -> tuple[list[CalculatedMetric], dict]:
    """Load computation configuration from JSON file."""
```

**What it does**: Reads calculated metrics and constants from JSON file.

**Returns**: Tuple of `(calculated_metrics, constants)`

**JSON file structure**:
```json
{
  "constants": {
    "target_recovery": 75,
    "max_pressure": 150,
    "days_in_month": 30
  },
  "computations": [
    {
      "name": "RO_Recovery_Rate",
      "type": "col",
      "expression": "df['Permeate_Flow'] / df['Feed_Flow'] * 100",
      "source_df": "raw"
    },
    {
      "name": "Average_Pressure",
      "type": "agg",
      "expression": "df['Feed_Pressure'].mean()",
      "source_df": "raw"
    }
  ]
}
```

**Step-by-step**:

1. **Load JSON**:
```python
with open(config_file, "r") as f:
    config_data = json.load(f)
```

2. **Extract constants**:
```python
constants = config_data.get("constants", {})
# If "constants" key doesn't exist, use empty dict
```

3. **Convert computations to CalculatedMetric objects**:
```python
calculated_metrics = []
computations_data = config_data.get("computations", [])

for comp_data in computations_data:
    calculated_metric = CalculatedMetric(**comp_data)
    calculated_metrics.append(calculated_metric)
```

---

#### Helper Methods

```python
def get_config(self) -> Optional[MetricsConfig]:
    """Get the loaded configuration."""
    return self.config
```

**What it does**: Returns the loaded config (or `None` if not loaded yet).

```python
def get_sensor_by_name(self, name: str) -> Optional[SensorMapping]:
    """Find sensor mapping by name."""
    if not self.config:
        raise RuntimeError("Configuration not loaded. Call load_config() first.")
    return self.config.get_sensor_by_name(name)
```

**What it does**: Convenience method that delegates to `config.get_sensor_by_name()`.

**Why check if config is loaded?**
```python
loader = ConfigLoader()
sensor = loader.get_sensor_by_name("Feed_Pressure")  # ❌ RuntimeError!
# Must call load_config() first!

loader.load_config(...)
sensor = loader.get_sensor_by_name("Feed_Pressure")  # ✅ Works!
```

---

## 3. dependency_resolver.py

### What Does This Module Do?

This module analyzes **dependencies** between metrics and determines:
1. Which sensors are needed to compute requested metrics
2. What order to compute metrics (some metrics depend on others)
3. Detects circular dependencies (A depends on B, B depends on A - impossible!)

**Real-world analogy**: Like a cooking recipe analyzer:
- Recipe: "Make cake"
- Dependencies: Need flour, eggs, sugar (ingredients)
- Computation order: Mix ingredients → Bake → Frost (must do in order!)
- Circular dependency: "To make A, you need B. To make B, you need A." (Impossible!)

---

### Imports Explained

```python
import re
import ast
import logging
from typing import Dict, List, Set, Tuple
from collections import defaultdict, deque
```

- **`re`**: Regular expressions (pattern matching in strings)
- **`ast`**: Abstract Syntax Tree (parse Python code into a tree structure)
- **`defaultdict`**: Dictionary that provides default values for missing keys
- **`deque`**: Double-ended queue (efficient for BFS/queue operations)

---

### Class: DependencyResolver

```python
class DependencyResolver:
    """Resolves dependencies between calculated metrics and sensors."""

    def __init__(self, config: MetricsConfig):
        self.config = config
        self.dependency_graph: Dict[str, Set[str]] = {}
        self.reverse_dependency_graph: Dict[str, Set[str]] = {}
        self._build_dependency_graph()
```

**What it does**: Analyzes metric expressions and builds dependency graphs.

**Data structures**:

1. **`dependency_graph`**: Maps each metric to what it depends on
```python
{
    "RO_Recovery_Rate": {"Feed_Flow", "Permeate_Flow"},
    "Efficiency": {"RO_Recovery_Rate", "Feed_Pressure"}
}
# "RO_Recovery_Rate" needs "Feed_Flow" and "Permeate_Flow"
# "Efficiency" needs "RO_Recovery_Rate" and "Feed_Pressure"
```

2. **`reverse_dependency_graph`**: Maps each item to what depends on it
```python
{
    "Feed_Flow": {"RO_Recovery_Rate"},
    "Permeate_Flow": {"RO_Recovery_Rate"},
    "RO_Recovery_Rate": {"Efficiency"}
}
# "Feed_Flow" is used by "RO_Recovery_Rate"
# "RO_Recovery_Rate" is used by "Efficiency"
```

**Visualization**:
```
Sensors:          Metrics:
Feed_Flow ────┐
              ├──> RO_Recovery_Rate ────> Efficiency
Permeate_Flow ┘

Feed_Pressure ──────────────────────────> Efficiency
```

---

#### Method: `parse_expression_dependencies()`

```python
def parse_expression_dependencies(self, expression: str) -> Set[str]:
    """
    Extract column and variable references from a computation expression.
    """
```

**What it does**: Analyzes a Python expression and finds all variables/columns it references.

**Example**:
```python
expression = "df['Feed_Flow'] / df['Permeate_Flow'] * 100"
dependencies = resolver.parse_expression_dependencies(expression)
# Result: {"Feed_Flow", "Permeate_Flow"}
```

**How it works using AST (Abstract Syntax Tree)**:

1. **Parse expression into tree structure**:
```python
tree = ast.parse(expression, mode="eval")
```

**What is an AST?** It's a tree representation of code:
```python
Expression: "df['Feed_Flow'] / df['Permeate_Flow'] * 100"

AST Tree:
    BinOp (*)
    ├── BinOp (/)
    │   ├── Subscript
    │   │   ├── Name: df
    │   │   └── Constant: 'Feed_Flow'
    │   └── Subscript
    │       ├── Name: df
    │       └── Constant: 'Permeate_Flow'
    └── Constant: 100
```

2. **Walk the tree and find references**:
```python
for node in ast.walk(tree):
    if isinstance(node, ast.Subscript):
        # Found df['column_name']
        if isinstance(node.slice, ast.Constant):
            column_name = node.slice.value
            if column_name in all_valid_refs:
                dependencies.add(column_name)
```

**Pattern matching**:
- `df['Feed_Flow']` → Extracts "Feed_Flow"
- `df['Permeate_Flow']` → Extracts "Permeate_Flow"
- Direct variable references like `target_recovery` → Extracts "target_recovery"

---

#### Method: `_build_dependency_graph()`

```python
def _build_dependency_graph(self) -> None:
    """Build complete dependency graph for all calculated metrics."""
```

**What it does**: Builds both forward and reverse dependency graphs for all metrics.

**Step-by-step**:

1. **Initialize graphs**:
```python
self.dependency_graph = {}
self.reverse_dependency_graph = defaultdict(set)
```

2. **Get all available items**:
```python
all_sensors = set(self.config.get_sensor_names())
all_metrics = set(self.config.get_metric_names())
all_constants = set(self.config.constants.keys())
all_columns = all_sensors | all_metrics | all_constants
```

3. **For each metric, parse dependencies**:
```python
for metric in self.config.calculated_metrics:
    dependencies = self.parse_expression_dependencies(metric.expression)

    # Filter to only valid columns
    valid_dependencies = dependencies & all_columns

    # Exclude constants (they're not sensors/metrics)
    metric_and_sensor_deps = valid_dependencies - all_constants

    # Store in forward graph
    self.dependency_graph[metric.name] = metric_and_sensor_deps

    # Store in reverse graph
    for dep in metric_and_sensor_deps:
        self.reverse_dependency_graph[dep].add(metric.name)
```

**Example result**:
```python
# Forward graph:
{
    "RO_Recovery_Rate": {"Feed_Flow", "Permeate_Flow"},
    "Efficiency": {"RO_Recovery_Rate", "Feed_Pressure"}
}

# Reverse graph:
{
    "Feed_Flow": {"RO_Recovery_Rate"},
    "Permeate_Flow": {"RO_Recovery_Rate"},
    "Feed_Pressure": {"Efficiency"},
    "RO_Recovery_Rate": {"Efficiency"}
}
```

---

#### Method: `resolve_dependencies()`

```python
def resolve_dependencies(
    self, requested_metrics: List[str]
) -> Tuple[Set[str], List[str]]:
    """
    Resolve dependencies for requested metrics and sensors.

    Returns:
        Tuple of (required_sensors, computation_order)
    """
```

**What it does**: Given a list of metrics you want, figures out:
1. What sensors to load from the database
2. What order to compute metrics

**Example**:
```python
requested = ["Efficiency"]
required_sensors, computation_order = resolver.resolve_dependencies(requested)

# Result:
# required_sensors = {"Feed_Flow", "Permeate_Flow", "Feed_Pressure"}
# computation_order = ["RO_Recovery_Rate", "Efficiency"]
```

**Why this order?** Because "Efficiency" depends on "RO_Recovery_Rate", which depends on sensors. Must compute dependencies first!

**Step-by-step algorithm**:

1. **Separate sensors from metrics in request**:
```python
requested_sensors = []
requested_only_metrics = []

for item in requested_metrics:
    if item in all_sensors:
        requested_sensors.append(item)
    elif item in all_metrics:
        requested_only_metrics.append(item)
```

2. **Find ALL dependent metrics using DFS (Depth-First Search)**:
```python
all_required_metrics = set()

def dfs(metric_name: str):
    if metric_name in visited:
        return
    visited.add(metric_name)

    if metric_name in self.dependency_graph:
        all_required_metrics.add(metric_name)
        for dep in self.dependency_graph[metric_name]:
            if dep in self.dependency_graph:  # It's a metric
                dfs(dep)

# Start DFS from each requested metric
for metric in requested_only_metrics:
    dfs(metric)
```

**DFS Visualization**:
```
Request: ["Efficiency"]

DFS traversal:
Efficiency
  ├── RO_Recovery_Rate (dependency - add to required)
  │     ├── Feed_Flow (sensor - stop here)
  │     └── Permeate_Flow (sensor - stop here)
  └── Feed_Pressure (sensor - stop here)

Result: all_required_metrics = {"Efficiency", "RO_Recovery_Rate"}
```

3. **Find all required sensors**:
```python
required_sensors = set(requested_sensors)  # Include direct requests

for metric in all_required_metrics:
    for dep in self.dependency_graph[metric]:
        if dep in all_sensors:
            required_sensors.add(dep)
```

4. **Compute topological order**:
```python
computation_order = self._topological_sort(all_required_metrics)
```

---

#### Method: `_topological_sort()`

```python
def _topological_sort(self, metrics: Set[str]) -> List[str]:
    """
    Compute topological ordering of metrics based on dependencies.

    Uses Kahn's algorithm.
    """
```

**What it does**: Orders metrics so dependencies are computed first.

**What is topological sort?**
- Given dependencies A → B → C (C depends on B, B depends on A)
- Topological order: [A, B, C] (compute A first, then B, then C)

**Kahn's Algorithm**:

1. **Build subgraph and count incoming edges**:
```python
subgraph = {metric: set() for metric in metrics}
in_degree = {metric: 0 for metric in metrics}

for metric in metrics:
    for dep in self.dependency_graph[metric]:
        if dep in metrics:
            subgraph[dep].add(metric)  # dep → metric edge
            in_degree[metric] += 1  # metric has one more dependency
```

**Example**:
```
Metrics: {A, B, C}
Dependencies: A → B, B → C

in_degree = {
    A: 0,  # No dependencies
    B: 1,  # Depends on A
    C: 1   # Depends on B
}
```

2. **Process metrics with no dependencies first**:
```python
queue = deque([metric for metric in metrics if in_degree[metric] == 0])
result = []

while queue:
    current = queue.popleft()
    result.append(current)

    # Reduce dependency count for neighbors
    for neighbor in subgraph[current]:
        in_degree[neighbor] -= 1
        if in_degree[neighbor] == 0:
            queue.append(neighbor)
```

**Step-by-step execution**:
```
Initial: queue = [A], result = []
Step 1: Process A, result = [A], queue = [B]
Step 2: Process B, result = [A, B], queue = [C]
Step 3: Process C, result = [A, B, C], queue = []
Done!
```

3. **Check for circular dependencies**:
```python
if len(result) != len(metrics):
    remaining = metrics - set(result)
    raise ValueError(f"Circular dependencies detected among metrics: {remaining}")
```

**Why check?** If we can't process all metrics, it means some have circular dependencies:
```
A depends on B
B depends on C
C depends on A  # ❌ Circular!
```

---

#### Helper Methods

```python
def get_metric_dependencies(self, metric_name: str) -> Set[str]:
    """Get direct dependencies for a specific metric."""
    return self.dependency_graph.get(metric_name, set())
```

**Example**:
```python
deps = resolver.get_metric_dependencies("Efficiency")
# Result: {"RO_Recovery_Rate", "Feed_Pressure"}
```

```python
def get_metrics_depending_on(self, column_name: str) -> Set[str]:
    """Get all metrics that depend on a specific column (sensor or metric)."""
    return self.reverse_dependency_graph.get(column_name, set())
```

**Example**:
```python
dependents = resolver.get_metrics_depending_on("Feed_Flow")
# Result: {"RO_Recovery_Rate", "Total_Flow", ...}
# All metrics that use Feed_Flow
```

---

#### Method: `validate_dependencies()`

```python
def validate_dependencies(self) -> Tuple[bool, List[str]]:
    """
    Validate the dependency graph for issues.

    Returns:
        Tuple of (is_valid, error_messages)
    """
```

**What it does**: Checks the configuration for problems.

**Validations**:

1. **Check for circular dependencies**:
```python
try:
    all_metrics = set(self.config.get_metric_names())
    self._topological_sort(all_metrics)
except ValueError as e:
    errors.append(f"Circular dependency detected: {e}")
```

2. **Check for missing dependencies**:
```python
all_columns = set(self.config.get_all_column_names())
for metric, deps in self.dependency_graph.items():
    missing_deps = deps - all_columns
    if missing_deps:
        errors.append(f"Metric '{metric}' has unknown dependencies: {missing_deps}")
```

**Example**:
```python
is_valid, errors = resolver.validate_dependencies()
if not is_valid:
    for error in errors:
        print(f"❌ {error}")
```

---

## 4. metric_service.py

### What Does This Module Do?

This is the **main service interface** that ties everything together. It:
1. Loads sensor data from TimescaleDB
2. Computes calculated metrics
3. Provides a unified API for getting data
4. Manages month availability for reports

**Real-world analogy**: Like a restaurant waiter - you tell them what you want, they figure out what ingredients to get from the kitchen, how to cook it, and bring you the final dish.

---

### Imports Explained

```python
import logging
import pandas as pd
from typing import Dict, List, Set, Any, Optional, Union
from datetime import datetime, date
from pathlib import Path
from dateutil.relativedelta import relativedelta
from sqlalchemy import create_engine, text
import asyncio
```

- **`pandas`**: Data manipulation library (DataFrames)
- **`datetime`**: Date/time handling
- **`relativedelta`**: Date arithmetic (add/subtract months)
- **`sqlalchemy`**: Database connection library

```python
from .models import MetricsConfig, SensorMapping
from .config_loader import ConfigLoader
from .dependency_resolver import DependencyResolver

from src.utilities.timescale_loader import load_data
from src.utilities.computation_sandbox import Sandbox
from src.utilities.computation_sandbox import RestrictedSeries
from src.report.report import filter_by_current_month
```

- Internal modules for data loading and computation

---

### Class: MetricService

```python
class MetricService:
    """Service for loading minimal sensor data and computing metrics on demand."""

    def __init__(
        self,
        db_url: str,
        config_loader: Optional[ConfigLoader] = None,
        dependency_resolver: Optional[DependencyResolver] = None,
    ):
```

**What it does**: Main service for working with TimescaleDB metrics.

**Parameters**:
- **`db_url`**: PostgreSQL connection string (e.g., "postgresql://user:pass@host:5432/db")
- **`config_loader`**: Optional custom config loader (creates default if not provided)
- **`dependency_resolver`**: Optional custom resolver (creates default if not provided)

**Initialization**:
```python
# Use provided config_loader or create default one
if config_loader is None:
    self.config_loader = ConfigLoader()
    self.config_loader.load_config(
        mapping_config_path=DEFAULT_MAPPING_CONFIG_PATH,
        computation_config_path=DEFAULT_COMPUTATION_CONFIG_PATH,
    )
else:
    self.config_loader = config_loader

self.dependency_resolver = dependency_resolver or DependencyResolver(
    self.config_loader.get_config()
)
```

**Usage**:
```python
# Simple usage (with defaults)
service = MetricService(db_url="postgresql://localhost/mydb")

# Advanced usage (custom config)
loader = ConfigLoader()
loader.load_config(...)
service = MetricService(db_url="...", config_loader=loader)
```

---

#### Method: `load_data()`

```python
def load_data(self, requested_metrics: List[str], month: datetime) -> pd.DataFrame:
    """
    Load only sensors needed to compute requested metrics.
    """
```

**What it does**: Intelligently loads ONLY the sensor data needed (not all 500 sensors!).

**Parameters**:
- **`requested_metrics`**: What you want (sensors and/or metrics)
- **`month`**: Which month to load data for

**Returns**: DataFrame with sensor data

**Step-by-step flow**:

1. **Resolve dependencies**:
```python
required_sensors, computation_order = (
    self.dependency_resolver.resolve_dependencies(requested_metrics)
)
```

**Example**:
```python
requested = ["Efficiency"]
# Resolver figures out: need Feed_Flow, Permeate_Flow, Feed_Pressure
```

2. **Get sensor mappings**:
```python
sensor_mappings = []
for sensor_name in required_sensors:
    sensor_mapping = config.get_sensor_by_name(sensor_name)
    if sensor_mapping:
        sensor_mappings.append(sensor_mapping.model_dump())
```

3. **Load data from database**:
```python
df = self._load_sensor_data(sensor_mappings, month, 10)
```

**Result**: DataFrame with timestamp and sensor columns
```
timestamp            Feed_Flow  Permeate_Flow  Feed_Pressure
2024-01-01 00:00:00  100.5      75.3          150.2
2024-01-01 01:00:00  102.1      76.8          151.0
2024-01-01 02:00:00  99.8       74.5          149.5
...
```

**Why is this efficient?**
- If you have 500 sensors but only need 3, it loads only 3
- Saves memory, network bandwidth, and processing time

---

#### Method: `_load_sensor_data()`

```python
def _load_sensor_data(
    self, sensor_mappings: List[Dict], month: datetime, batch_size: int
) -> pd.DataFrame:
    """Load sensor data using the existing loader infrastructure."""
```

**What it does**: Wrapper around the low-level data loader.

**Key operations**:

1. **Load from TimescaleDB**:
```python
df = load_data(sensor_mappings, month, self.db_url, batch_size)
```

2. **Ensure timestamp column exists**:
```python
if "timestamp" not in df.columns:
    df.reset_index(inplace=True)
    if "hour" in df.columns:
        df.rename(columns={"hour": "timestamp"}, inplace=True)
```

3. **Handle timezone conversion**:
```python
if hasattr(df["timestamp"], "dt") and df["timestamp"].dt.tz is not None:
    df["timestamp"] = df["timestamp"].dt.tz_convert(None)
```

**Why remove timezone?** Simplifies downstream processing - all times are UTC.

4. **Sort by timestamp**:
```python
if not df.empty and "timestamp" in df.columns:
    return df.sort_values("timestamp")
```

---

#### Method: `compute_metrics()`

```python
def compute_metrics(
    self,
    df: pd.DataFrame,
    requested_metrics: List[str],
    month: datetime,
) -> Dict[str, Any]:
    """
    Compute requested metrics from loaded sensor data.
    """
```

**What it does**: Computes calculated metrics from sensor data.

**Parameters**:
- **`df`**: DataFrame with sensor data
- **`requested_metrics`**: Metrics to compute
- **`month`**: Month for context

**Returns**: Dictionary with scalars and dataframes

**Step-by-step**:

1. **Get computation order**:
```python
_, computation_order = self.dependency_resolver.resolve_dependencies(
    requested_metrics
)
```

**Example**: `["RO_Recovery_Rate", "Efficiency"]` (dependencies first)

2. **Initialize working dataframes**:
```python
results = {}
dataframes = {"raw": df.copy()}

# Initialize empty dataframes for other types
for metric in config.calculated_metrics:
    if metric.dest_df and metric.dest_df not in dataframes:
        dataframes[metric.dest_df] = pd.DataFrame(columns=["timestamp"])
```

**Why multiple dataframes?**
- "raw": Original sensor data
- "hourly": Hourly aggregates
- "daily": Daily aggregates
- Keeps different time scales separate

3. **Set up parameters**:
```python
days_in_month = pd.Timestamp(month).days_in_month
params = {
    "report_date": month.strftime("%Y-%m"),
    "days_in_month": days_in_month,
}
```

4. **Compute each metric in order**:
```python
for metric_name in computation_order:
    metric = config.get_metric_by_name(metric_name)

    result = self._compute_single_metric(
        metric, dataframes, config.constants, params
    )

    # Only include explicitly requested metrics in results
    if metric_name in requested_metrics:
        results[metric_name] = result
```

**Why compute intermediate metrics?** They're dependencies, needed for final metrics.

5. **Return results**:
```python
return {"scalars": results, "dataframes": dataframes}
```

---

#### Method: `_compute_single_metric()`

```python
def _compute_single_metric(
    self,
    metric,
    dataframes: Dict[str, pd.DataFrame],
    constants: Dict[str, Any],
    params: Dict[str, Any],
) -> Any:
    """Compute a single metric using the sandbox system."""
```

**What it does**: Executes one metric computation in a sandboxed environment.

**Sandbox?** A restricted Python execution environment for security:
- Can't access files
- Can't import modules
- Can't execute arbitrary code
- Only has access to DataFrame operations and approved functions

**Step-by-step**:

1. **Get source dataframe**:
```python
source_df_name = metric.source_df or "raw"
source_df = dataframes[source_df_name]
```

2. **Filter by month if needed** (for aggregations):
```python
if metric.type in ["agg", "constant"] and params.get("report_date"):
    source_df = filter_by_current_month(source_df, params["report_date"])
```

3. **Execute in sandbox**:
```python
sandbox = Sandbox(df=source_df, constants=constants, params=params)
result = sandbox.execute(metric.expression)
```

**Example execution**:
```python
# Expression: "df['Feed_Flow'].mean()"
# Sandbox provides:
#   - df: The dataframe
#   - constants: {"target": 75}
#   - params: {"report_date": "2024-01", "days_in_month": 31}

result = sandbox.execute("df['Feed_Flow'].mean()")
# Result: 101.5 (average of Feed_Flow column)
```

4. **Handle result based on metric type**:

**Type: "col" (column)**
```python
if metric.type == "col":
    dataframes[source_df_name][metric.name] = result
    return f"Added column {metric.name} to {source_df_name} dataframe"
```
- Adds a new column to the dataframe

**Type: "bin" (binned/aggregated series)**
```python
elif metric.type == "bin":
    dest_df_name = metric.dest_df
    # Create or merge with destination dataframe
    # Stores time-series data at different granularity
```
- Moves data to a different dataframe (e.g., hourly → daily)

**Type: "agg" or "constant" (scalar)**
```python
else:
    return result  # Scalar value
```
- Returns a single number

---

#### Method: `get_available_items()`

```python
def get_available_items(self) -> Dict[str, List[str]]:
    """Get all available sensors and calculated metrics."""
```

**What it does**: Lists everything available.

**Example**:
```python
items = service.get_available_items()
# Result:
{
    "sensors": ["Feed_Flow", "Permeate_Flow", "Feed_Pressure", ...],
    "metrics": ["RO_Recovery_Rate", "Efficiency", ...]
}
```

---

#### Method: `validate_items()`

```python
def validate_items(self, items: List[str]) -> Dict[str, List[str]]:
    """Validate a list of sensor/metric names and categorize them."""
```

**What it does**: Checks if requested items exist and categorizes them.

**Example**:
```python
result = service.validate_items(["Feed_Flow", "Efficiency", "InvalidItem"])
# Result:
{
    "valid": ["Feed_Flow", "Efficiency"],
    "invalid": ["InvalidItem"],
    "sensors": ["Feed_Flow"],
    "metrics": ["Efficiency"]
}
```

---

#### Method: `get_item_info()`

```python
def get_item_info(self, item_name: str) -> Optional[Dict[str, Any]]:
    """Get detailed information about a sensor or metric."""
```

**What it does**: Returns metadata about a sensor or metric.

**For sensors**:
```python
info = service.get_item_info("Feed_Flow")
# Result:
{
    "name": "Feed_Flow",
    "type": "sensor",
    "tagId": 12345,
    "unit": "GPM",
    "deviceId": "RO_Unit_1",
    "tagPath": "Plant/RO_Unit_1/Feed_Flow"
}
```

**For metrics**:
```python
info = service.get_item_info("Efficiency")
# Result:
{
    "name": "Efficiency",
    "type": "metric",
    "expression": "df['RO_Recovery_Rate'] / target_recovery * 100",
    "metric_type": "agg",
    "source_df": "raw",
    "dest_df": None,
    "dependencies": ["RO_Recovery_Rate"],
    "required_sensors": ["Feed_Flow", "Permeate_Flow", "Feed_Pressure"],
    "computation_order": ["RO_Recovery_Rate", "Efficiency"]
}
```

---

#### Method: `get_data()` - Main API

```python
def get_data(self, items: List[str], month: datetime) -> Dict[str, Any]:
    """
    Main unified API to get data for sensors and/or metrics for a specific month.
    """
```

**What it does**: **The main method you call** to get any data.

**Example usage**:
```python
from datetime import datetime

service = MetricService(db_url="...")
result = service.get_data(
    items=["Feed_Flow", "Permeate_Flow", "Efficiency"],
    month=datetime(2024, 1, 1)
)

print(result["data"]["Feed_Flow"])  # Sensor time-series
print(result["data"]["Efficiency"])  # Computed metric value
print(result["metadata"])  # What was loaded/computed
```

**Step-by-step flow**:

1. **Validate requested items**:
```python
validation = self.validate_items(items)
if validation["invalid"]:
    logger.warning(f"Invalid items requested: {validation['invalid']}")
```

2. **Load sensor data**:
```python
df = self.load_data(requested_metrics=all_requested_items, month=month)
```

3. **Add sensor data to results**:
```python
for sensor_name in requested_sensors:
    if sensor_name in df.columns:
        result_data[sensor_name] = df[sensor_name]
```

4. **Compute metrics**:
```python
if requested_metrics:
    computed_result = self.compute_metrics(
        df=df, requested_metrics=requested_metrics, month=month
    )
    result_data.update(computed_result["scalars"])
```

5. **Return with metadata**:
```python
return {
    "data": result_data,
    "metadata": {
        "month": month.strftime("%Y-%m"),
        "requested_items": items,
        "invalid_items": validation["invalid"],
        "loaded_sensors": loaded_sensors,
        "computed_metrics": list(computed_result.get("scalars", {}).keys()),
        "data_shape": df.shape
    }
}
```

---

#### Method: `get_available_months()`

```python
def get_available_months(self, use_cache: bool = True) -> List[str]:
    """
    Get list of months available for report generation.

    A month is available if:
    1. It has a corresponding TimescaleDB table
    2. There is at least one month of trailing data before it
    """
```

**What it does**: Lists months you can generate reports for.

**Why "trailing data" requirement?**
- To compute monthly comparisons (this month vs last month)
- To calculate trends
- To have context for the current month's data

**Example**:
```python
months = service.get_available_months()
# Result: ["2023-12", "2024-01", "2024-02", "2024-03"]
```

**Step-by-step**:

1. **Get data months** (months with tables):
```python
data_months = self._get_data_months()
# Result: ["2023-11", "2023-12", "2024-01", "2024-02", "2024-03"]
```

2. **Apply trailing data rule**:
```python
available_months = self._apply_trailing_data_rule(data_months)
# Result: ["2023-12", "2024-01", "2024-02", "2024-03"]
# (2023-11 removed because it has no previous month)
```

---

#### Method: `_get_data_months()`

```python
def _get_data_months(self) -> List[str]:
    """Get months for which we have data by checking table existence."""
```

**What it does**: Queries PostgreSQL to find available monthly tables.

**TimescaleDB structure**: Data is partitioned by month into separate tables:
```
sqlt_data_1_2023_11  (November 2023)
sqlt_data_1_2023_12  (December 2023)
sqlt_data_1_2024_01  (January 2024)
sqlt_data_1_2024_02  (February 2024)
```

**SQL query**:
```sql
SELECT tablename
FROM pg_tables
WHERE schemaname = 'public'
AND tablename ~ '^sqlt_data_1_[0-9]{4}_[0-9]{2}$'
ORDER BY tablename;
```

**Regex explained**: `^sqlt_data_1_[0-9]{4}_[0-9]{2}$`
- `^` = Start of string
- `sqlt_data_1_` = Literal prefix
- `[0-9]{4}` = Four digits (year)
- `_` = Underscore
- `[0-9]{2}` = Two digits (month)
- `$` = End of string

**Extract month strings**:
```python
for table_name in table_names:
    # table_name = "sqlt_data_1_2024_01"
    parts = table_name.split("_")
    # parts = ["sqlt", "data", "1", "2024", "01"]
    year = parts[3]   # "2024"
    month = parts[4]  # "01"
    month_str = f"{year}-{month}"  # "2024-01"
    months.append(month_str)
```

---

#### Method: `_apply_trailing_data_rule()`

```python
def _apply_trailing_data_rule(self, months: List[str]) -> List[str]:
    """
    Apply the "one month trailing data" rule.
    """
```

**What it does**: Filters months to only include those with previous month data.

**Algorithm**:
```python
for month_str in sorted_months:
    current_date = datetime.strptime(month_str, "%Y-%m").date()
    previous_date = current_date - relativedelta(months=1)
    previous_month_str = previous_date.strftime("%Y-%m")

    # If the previous month has data, this month is reportable
    if previous_month_str in months_set:
        available_months.append(month_str)
```

**Example**:
```
Input: ["2023-11", "2023-12", "2024-01", "2024-02"]

Check 2023-11: Previous month is 2023-10 → NOT in list → ❌ Skip
Check 2023-12: Previous month is 2023-11 → IN list → ✅ Include
Check 2024-01: Previous month is 2023-12 → IN list → ✅ Include
Check 2024-02: Previous month is 2024-01 → IN list → ✅ Include

Output: ["2023-12", "2024-01", "2024-02"]
```

---

#### Method: `is_month_available()`

```python
def is_month_available(self, month: str) -> bool:
    """Check if a specific month is available for reporting."""
```

**Example**:
```python
if service.is_month_available("2024-01"):
    print("Can generate report for January 2024")
else:
    print("January 2024 not available")
```

---

#### Method: `get_latest_data_month()`

```python
def get_latest_data_month(self) -> str:
    """Get the latest month for which we have data."""
```

**Example**:
```python
latest = service.get_latest_data_month()
# Result: "2024-03"
```

---

## 5. __init__.py

### What Does This Module Do?

This is the **package initializer** that makes the timescale folder a Python package and controls what gets exported.

---

### Complete Code

```python
"""
Shared TimescaleDB configuration infrastructure for report generation and agents.

This module provides centralized configuration management for sensor mappings,
calculated metrics, and dependency resolution across the application.
"""

from .models import SensorMapping, CalculatedMetric, MetricsConfig
from .config_loader import ConfigLoader
from .dependency_resolver import DependencyResolver
from .metric_service import MetricService

__all__ = [
    "SensorMapping",
    "CalculatedMetric",
    "MetricsConfig",
    "ConfigLoader",
    "DependencyResolver",
    "MetricService",
]
```

**What `__all__` does**: Controls what's exported when someone does `from timescale import *`

**Usage example**:
```python
# Instead of:
from src.services.timescale.metric_service import MetricService
from src.services.timescale.models import SensorMapping

# You can do:
from src.services.timescale import MetricService, SensorMapping
```

---

## How Everything Works Together

### The Big Picture

```
1. Startup:
   ConfigLoader reads JSON files
   ↓
   Validates data → Creates MetricsConfig
   ↓
   DependencyResolver analyzes expressions
   ↓
   Builds dependency graphs

2. Request: "Get Efficiency for January 2024"
   ↓
   MetricService.get_data(["Efficiency"], datetime(2024, 1, 1))
   ↓
   DependencyResolver: "Need Feed_Flow, Permeate_Flow, Feed_Pressure"
   ↓
   Load data from TimescaleDB (only those 3 sensors)
   ↓
   Compute RO_Recovery_Rate (dependency)
   ↓
   Compute Efficiency
   ↓
   Return results
```

---

### Real-World Example

Let's walk through a complete example:

#### 1. Configuration Files

**mapping_config.json** (Sensor definitions):
```json
[
  {
    "name": "Feed_Flow",
    "unit": "GPM",
    "deviceId": "RO_Unit_1",
    "tagId": 1001,
    "tagPath": "Plant/RO_Unit_1/Feed_Flow"
  },
  {
    "name": "Permeate_Flow",
    "unit": "GPM",
    "deviceId": "RO_Unit_1",
    "tagId": 1002,
    "tagPath": "Plant/RO_Unit_1/Permeate_Flow"
  },
  {
    "name": "Feed_Pressure",
    "unit": "PSI",
    "deviceId": "RO_Unit_1",
    "tagId": 1003,
    "tagPath": "Plant/RO_Unit_1/Feed_Pressure"
  }
]
```

**config.json** (Metric definitions):
```json
{
  "constants": {
    "target_recovery": 75
  },
  "computations": [
    {
      "name": "RO_Recovery_Rate",
      "type": "col",
      "expression": "df['Permeate_Flow'] / df['Feed_Flow'] * 100",
      "source_df": "raw"
    },
    {
      "name": "Avg_Recovery_Rate",
      "type": "agg",
      "expression": "df['RO_Recovery_Rate'].mean()",
      "source_df": "raw"
    },
    {
      "name": "Efficiency",
      "type": "agg",
      "expression": "df['RO_Recovery_Rate'].mean() / target_recovery * 100",
      "source_df": "raw"
    }
  ]
}
```

#### 2. Initialization

```python
from datetime import datetime
from src.services.timescale import MetricService

# Create service (loads config automatically)
service = MetricService(
    db_url="postgresql://user:pass@localhost:5432/timescaledb"
)
```

**What happens**:
1. ConfigLoader loads JSON files
2. Creates SensorMapping objects (3 sensors)
3. Creates CalculatedMetric objects (3 metrics)
4. DependencyResolver builds graphs:
   ```
   RO_Recovery_Rate → depends on [Feed_Flow, Permeate_Flow]
   Avg_Recovery_Rate → depends on [RO_Recovery_Rate]
   Efficiency → depends on [RO_Recovery_Rate]
   ```

#### 3. User Request

```python
# Get efficiency for January 2024
result = service.get_data(
    items=["Efficiency"],
    month=datetime(2024, 1, 1)
)
```

#### 4. Dependency Resolution

```python
# DependencyResolver.resolve_dependencies(["Efficiency"])

Step 1: Find what "Efficiency" depends on
  → Expression: "df['RO_Recovery_Rate'].mean() / target_recovery * 100"
  → Depends on: RO_Recovery_Rate

Step 2: Find what "RO_Recovery_Rate" depends on
  → Expression: "df['Permeate_Flow'] / df['Feed_Flow'] * 100"
  → Depends on: Feed_Flow, Permeate_Flow

Step 3: Result
  required_sensors = {Feed_Flow, Permeate_Flow}
  computation_order = [RO_Recovery_Rate, Efficiency]
```

#### 5. Data Loading

```python
# Load ONLY required sensors from TimescaleDB
SELECT timestamp,
       value as "Feed_Flow"
FROM sqlt_data_1_2024_01
WHERE tagId = 1001;

SELECT timestamp,
       value as "Permeate_Flow"
FROM sqlt_data_1_2024_01
WHERE tagId = 1002;

# Result DataFrame:
timestamp            Feed_Flow  Permeate_Flow
2024-01-01 00:00:00  100.0      75.0
2024-01-01 01:00:00  102.0      76.5
2024-01-01 02:00:00  101.5      76.1
...
```

#### 6. Metric Computation

**Compute RO_Recovery_Rate** (first in order):
```python
sandbox.execute("df['Permeate_Flow'] / df['Feed_Flow'] * 100")

# Result: New column added
timestamp            Feed_Flow  Permeate_Flow  RO_Recovery_Rate
2024-01-01 00:00:00  100.0      75.0          75.0
2024-01-01 01:00:00  102.0      76.5          75.0
2024-01-01 02:00:00  101.5      76.1          75.0
...
```

**Compute Efficiency** (second in order):
```python
sandbox.execute("df['RO_Recovery_Rate'].mean() / target_recovery * 100")

# Result: Scalar value
99.3
```

#### 7. Return Results

```python
{
    "data": {
        "Efficiency": 99.3
    },
    "metadata": {
        "month": "2024-01",
        "requested_items": ["Efficiency"],
        "invalid_items": [],
        "loaded_sensors": ["Feed_Flow", "Permeate_Flow"],
        "computed_metrics": ["Efficiency"],
        "data_shape": (744, 3)  # 744 hours in January, 3 columns
    }
}
```

---

## Key Concepts Explained

### 1. Time-Series Data

**What it is**: Data with timestamps, showing how values change over time.

**Example**:
```
Temperature Sensor:
2024-01-01 00:00:00 → 72°F
2024-01-01 01:00:00 → 73°F
2024-01-01 02:00:00 → 74°F
```

### 2. TimescaleDB

**What it is**: PostgreSQL extension optimized for time-series data.

**Key features**:
- Automatic partitioning by time (one table per month)
- Fast queries for time ranges
- Efficient compression

### 3. Pandas DataFrame

**What it is**: A 2D table (like Excel) in Python.

**Example**:
```python
import pandas as pd

df = pd.DataFrame({
    'timestamp': ['2024-01-01', '2024-01-02'],
    'temperature': [72, 73],
    'humidity': [45, 47]
})

print(df)
#     timestamp  temperature  humidity
# 0  2024-01-01           72        45
# 1  2024-01-02           73        47
```

### 4. Dependency Graph

**What it is**: A graph showing which metrics depend on others.

**Example**:
```
Feed_Flow ────┐
              ├──> RO_Recovery_Rate ──> Efficiency
Permeate_Flow ┘
```

### 5. Topological Sort

**What it is**: Ordering nodes so dependencies come first.

**Example**:
```
Graph: A → B → C
Topological order: [A, B, C]
(A has no dependencies, B depends on A, C depends on B)
```

---

## Performance Optimizations

### 1. Selective Loading

**Problem**: Loading all 500 sensors wastes time/memory.

**Solution**: Only load sensors needed for requested metrics.

**Impact**:
- Request 1 metric that needs 5 sensors
- Load 5 sensors instead of 500 (100x less data!)

### 2. Lazy Computation

**Problem**: Computing all metrics upfront is wasteful.

**Solution**: Only compute requested metrics (and their dependencies).

**Impact**:
- Request 1 metric that depends on 2 others
- Compute 3 metrics instead of 100

### 3. Batch Loading

**Problem**: Loading data row-by-row is slow.

**Solution**: Load data in batches.

```python
df = self._load_sensor_data(sensor_mappings, month, batch_size=10)
```

---

## Common Use Cases

### Use Case 1: Generate Monthly Report

```python
service = MetricService(db_url="...")

# Get all metrics for January 2024
metrics = [
    "Avg_Recovery_Rate",
    "Efficiency",
    "Total_Permeate_Volume",
    "Average_Feed_Pressure"
]

result = service.get_data(
    items=metrics,
    month=datetime(2024, 1, 1)
)

# Use in report
print(f"Efficiency: {result['data']['Efficiency']:.1f}%")
```

### Use Case 2: Validate Configuration

```python
service = MetricService(db_url="...")
resolver = service.dependency_resolver

# Check for issues
is_valid, errors = resolver.validate_dependencies()
if not is_valid:
    for error in errors:
        print(f"❌ {error}")
```

### Use Case 3: Explore Available Data

```python
service = MetricService(db_url="...")

# What months can I generate reports for?
months = service.get_available_months()
print(f"Available: {months}")

# What sensors/metrics exist?
items = service.get_available_items()
print(f"Sensors: {len(items['sensors'])}")
print(f"Metrics: {len(items['metrics'])}")

# Get details about a specific metric
info = service.get_item_info("Efficiency")
print(f"Expression: {info['expression']}")
print(f"Dependencies: {info['dependencies']}")
```

---

## Troubleshooting Guide

### Issue 1: "Configuration not loaded"

**Error**:
```
RuntimeError: Configuration not loaded. Call load_config() first.
```

**Cause**: Trying to use ConfigLoader before calling `load_config()`.

**Solution**:
```python
loader = ConfigLoader()
loader.load_config(
    mapping_config_path="...",
    computation_config_path="..."
)
```

---

### Issue 2: "Circular dependencies detected"

**Error**:
```
ValueError: Circular dependencies detected among metrics: {'A', 'B', 'C'}
```

**Cause**: Metrics depend on each other in a circle.

**Example**:
```
A depends on B
B depends on C
C depends on A  # ❌ Circular!
```

**Solution**: Fix the configuration to remove circular dependencies.

---

### Issue 3: "Unknown metrics requested"

**Error**:
```
ValueError: Unknown metrics requested: {'InvalidMetric'}
```

**Cause**: Requested a metric that doesn't exist.

**Solution**:
```python
# Check available metrics first
available = service.get_available_items()
print(available['metrics'])

# Validate before requesting
validation = service.validate_items(["MyMetric"])
if validation['invalid']:
    print(f"Invalid: {validation['invalid']}")
```

---

### Issue 4: "No data for month"

**Cause**: Requested month doesn't have data in TimescaleDB.

**Solution**:
```python
# Check which months are available
months = service.get_available_months()
print(f"Available: {months}")

# Check specific month
if service.is_month_available("2024-01"):
    result = service.get_data(...)
else:
    print("Month not available")
```

---

### Issue 5: Database connection failed

**Error**:
```
sqlalchemy.exc.OperationalError: could not connect to server
```

**Cause**: Invalid database URL or database not running.

**Solution**:
1. Check database is running
2. Verify connection string format:
   ```python
   db_url = "postgresql://username:password@host:port/database"
   # Example:
   db_url = "postgresql://admin:secret@localhost:5432/timescaledb"
   ```

---

## Best Practices

### 1. Validate Configuration at Startup

```python
service = MetricService(db_url="...")
is_valid, errors = service.dependency_resolver.validate_dependencies()

if not is_valid:
    logger.error("Configuration errors:")
    for error in errors:
        logger.error(f"  - {error}")
    raise RuntimeError("Invalid configuration")
```

### 2. Cache Service Instance

```python
# ✅ Good - Create once, reuse
_service = None

def get_service():
    global _service
    if _service is None:
        _service = MetricService(db_url="...")
    return _service

# ❌ Bad - Creates new service every time
def get_data(items, month):
    service = MetricService(db_url="...")  # Slow!
    return service.get_data(items, month)
```

### 3. Batch Requests

```python
# ✅ Good - Request multiple metrics at once
result = service.get_data(
    items=["Metric1", "Metric2", "Metric3"],
    month=month
)

# ❌ Bad - Multiple individual requests
result1 = service.get_data(items=["Metric1"], month=month)
result2 = service.get_data(items=["Metric2"], month=month)
result3 = service.get_data(items=["Metric3"], month=month)
```

### 4. Handle Missing Data Gracefully

```python
result = service.get_data(items=["Metric1"], month=month)

if "Metric1" in result["data"]:
    value = result["data"]["Metric1"]
else:
    logger.warning("Metric1 not available")
    value = None
```

---

## Summary

The TimescaleDB services provide a sophisticated system for:

1. **Loading** sensor data efficiently
2. **Computing** derived metrics with dependency management
3. **Validating** configurations
4. **Optimizing** performance through selective loading

**Key components**:
- **models.py**: Data validation
- **config_loader.py**: Configuration management
- **dependency_resolver.py**: Dependency analysis
- **metric_service.py**: Main service interface
- **__init__.py**: Package exports

**Design patterns used**:
- **Dependency Injection**: Services can be customized
- **Lazy Loading**: Load only what's needed
- **Validation**: Pydantic ensures data correctness
- **Graph Algorithms**: Topological sort for computation order
- **Sandbox Execution**: Secure metric computation

---

**Generated**: 2025-12-11
**For**: Vivid Cloud Agentic Colab API
**Author**: Claude Code (AI Assistant)
