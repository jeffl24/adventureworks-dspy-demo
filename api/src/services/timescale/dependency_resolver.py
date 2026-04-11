"""
Dependency resolver for calculated metrics.

This module analyzes computation expressions to build dependency graphs,
resolve minimal sensor requirements, and determine computation execution order.
"""

import re
import ast
import logging
from typing import Dict, List, Set, Tuple
from collections import defaultdict, deque

from .models import MetricsConfig, CalculatedMetric

logger = logging.getLogger(__name__)


class DependencyResolver:
    """Resolves dependencies between calculated metrics and sensors."""

    def __init__(self, config: MetricsConfig):
        self.config = config
        self.dependency_graph: Dict[str, Set[str]] = {}
        self.reverse_dependency_graph: Dict[str, Set[str]] = {}
        self._build_dependency_graph()

    def parse_expression_dependencies(self, expression: str) -> Set[str]:
        """
        Extract column and variable references from a computation expression.

        Uses AST parsing to find:
        1. df['column_name'] patterns (sensors/computed columns)
        2. any_expression['column_name'] patterns (e.g., groupby results)
        3. Direct variable references (constants/aggregate scalars)

        Args:
            expression: The computation expression to parse

        Returns:
            Set of column/variable names referenced in the expression
        """
        dependencies = set()

        # Get all available names for validation
        all_sensors = set(self.config.get_sensor_names())
        all_metrics = set(self.config.get_metric_names())
        all_constants = set(self.config.constants.keys())
        all_valid_refs = all_sensors | all_metrics | all_constants

        try:
            # Parse expression into AST
            tree = ast.parse(expression, mode="eval")

            # Walk AST to find variable references
            for node in ast.walk(tree):
                if isinstance(node, ast.Subscript):
                    # Handle subscript patterns like df['column_name'] or groupby_result['column_name']
                    if isinstance(node.slice, ast.Constant) and isinstance(
                        node.slice.value, str
                    ):
                        column_name = node.slice.value

                        # Check if this is a valid column reference
                        if column_name in all_valid_refs:
                            dependencies.add(column_name)

                elif isinstance(node, ast.Name):
                    # Handle direct variable references
                    var_name = node.id
                    if var_name in all_valid_refs:
                        dependencies.add(var_name)

        except SyntaxError as e:
            logger.warning(f"Failed to parse expression '{expression}': {e}")
            raise e

        logger.debug(f"Expression '{expression[:50]}...' depends on: {dependencies}")
        return dependencies

    def _build_dependency_graph(self) -> None:
        """Build complete dependency graph for all calculated metrics."""
        logger.info("Building dependency graph...")

        # Initialize graphs
        self.dependency_graph = {}
        self.reverse_dependency_graph = defaultdict(set)

        # Get all available column names (sensors + metrics + constants)
        all_sensors = set(self.config.get_sensor_names())
        all_metrics = set(self.config.get_metric_names())
        all_constants = set(self.config.constants.keys())
        all_columns = all_sensors | all_metrics | all_constants

        logger.debug(f"Available sensors: {len(all_sensors)}")
        logger.debug(f"Available metrics: {len(all_metrics)}")
        logger.debug(f"Available constants: {len(all_constants)}")

        # Build dependency graph for each calculated metric
        for metric in self.config.calculated_metrics:
            dependencies = self.parse_expression_dependencies(metric.expression)

            # Filter dependencies to only include valid column names
            valid_dependencies = dependencies & all_columns
            invalid_dependencies = dependencies - all_columns

            if invalid_dependencies:
                logger.warning(
                    f"Metric '{metric.name}' references unknown columns: {invalid_dependencies}"
                )

            # Store dependencies (exclude constants from the dependency graph for sensor resolution)
            metric_and_sensor_deps = valid_dependencies - all_constants
            self.dependency_graph[metric.name] = metric_and_sensor_deps

            # Debug logging for problematic metrics
            if metric.name == "RO_A_Recovery":
                logger.debug(f"DEBUG {metric.name}:")
                logger.debug(f"  Raw dependencies: {dependencies}")
                logger.debug(f"  Valid dependencies: {valid_dependencies}")
                logger.debug(
                    f"  Constants to exclude: {valid_dependencies & all_constants}"
                )
                logger.debug(f"  Final stored dependencies: {metric_and_sensor_deps}")

            # Build reverse dependency graph
            for dep in metric_and_sensor_deps:
                self.reverse_dependency_graph[dep].add(metric.name)

        logger.info(f"Built dependency graph for {len(self.dependency_graph)} metrics")
        self._log_dependency_summary()

    def _log_dependency_summary(self) -> None:
        """Log summary of dependency graph for debugging."""
        logger.debug("Dependency graph summary:")
        for metric, deps in self.dependency_graph.items():
            logger.debug(f"  {metric} -> {deps}")

    def resolve_dependencies(
        self, requested_metrics: List[str]
    ) -> Tuple[Set[str], List[str]]:
        """
        Resolve dependencies for requested metrics and sensors.

        Args:
            requested_metrics: List of metric/sensor names to compute

        Returns:
            Tuple of (required_sensors, computation_order)
            - required_sensors: Set of sensor names needed to compute the metrics
            - computation_order: List of metrics in topological execution order

        Raises:
            ValueError: If requested metrics have circular dependencies or don't exist
        """
        logger.info(f"Resolving dependencies for metrics: {requested_metrics}")

        # Separate sensors and metrics from the request
        all_metrics = set(self.config.get_metric_names())
        all_sensors = set(self.config.get_sensor_names())

        requested_sensors = []
        requested_only_metrics = []
        invalid_requests = []

        for item in requested_metrics:
            if item in all_sensors:
                requested_sensors.append(item)
            elif item in all_metrics:
                requested_only_metrics.append(item)
            else:
                invalid_requests.append(item)

        # Validate that all requested items exist
        if invalid_requests:
            raise ValueError(f"Unknown metrics requested: {set(invalid_requests)}")

        # Find all dependent metrics using DFS (only for requested metrics, not sensors)
        all_required_metrics = set()
        visited = set()

        def dfs(metric_name: str):
            if metric_name in visited:
                return
            visited.add(metric_name)

            if metric_name in self.dependency_graph:
                all_required_metrics.add(metric_name)
                for dep in self.dependency_graph[metric_name]:
                    # Only recurse if dependency is a metric (not a sensor)
                    if dep in self.dependency_graph:
                        dfs(dep)

        # Start DFS from each requested metric (not sensors)
        for metric in requested_only_metrics:
            dfs(metric)

        # Find all required sensors
        required_sensors = set(requested_sensors)  # Include directly requested sensors

        # Add sensors needed by computed metrics
        for metric in all_required_metrics:
            for dep in self.dependency_graph[metric]:
                if dep in all_sensors:
                    required_sensors.add(dep)

        # Compute topological order for metrics (sensors don't need computation order)
        computation_order = self._topological_sort(all_required_metrics)

        logger.info(f"Resolved dependencies:")
        logger.info(f"  Required sensors: {len(required_sensors)}")
        logger.info(f"  Computation order: {computation_order}")

        return required_sensors, computation_order

    def _topological_sort(self, metrics: Set[str]) -> List[str]:
        """
        Compute topological ordering of metrics based on dependencies.

        Args:
            metrics: Set of metric names to order

        Returns:
            List of metrics in dependency order (dependencies first)

        Raises:
            ValueError: If circular dependencies are detected
        """
        # Build subgraph for only the metrics we need
        subgraph = {metric: set() for metric in metrics}
        in_degree = {metric: 0 for metric in metrics}

        for metric in metrics:
            if metric in self.dependency_graph:
                for dep in self.dependency_graph[metric]:
                    if dep in metrics:  # Only include edges to other required metrics
                        subgraph[dep].add(metric)
                        in_degree[metric] += 1

        # Kahn's algorithm for topological sorting
        queue = deque([metric for metric in metrics if in_degree[metric] == 0])
        result = []

        while queue:
            current = queue.popleft()
            result.append(current)

            for neighbor in subgraph[current]:
                in_degree[neighbor] -= 1
                if in_degree[neighbor] == 0:
                    queue.append(neighbor)

        # Check for circular dependencies
        if len(result) != len(metrics):
            remaining = metrics - set(result)
            raise ValueError(
                f"Circular dependencies detected among metrics: {remaining}"
            )

        return result

    def get_metric_dependencies(self, metric_name: str) -> Set[str]:
        """Get direct dependencies for a specific metric."""
        return self.dependency_graph.get(metric_name, set())

    def get_metrics_depending_on(self, column_name: str) -> Set[str]:
        """Get all metrics that depend on a specific column (sensor or metric)."""
        return self.reverse_dependency_graph.get(column_name, set())

    def validate_dependencies(self) -> Tuple[bool, List[str]]:
        """
        Validate the dependency graph for issues.

        Returns:
            Tuple of (is_valid, error_messages)
        """
        errors = []

        # Check for circular dependencies by attempting to sort all metrics
        try:
            all_metrics = set(self.config.get_metric_names())
            self._topological_sort(all_metrics)
        except ValueError as e:
            errors.append(f"Circular dependency detected: {e}")

        # Check for missing dependencies
        all_columns = set(self.config.get_all_column_names())
        for metric, deps in self.dependency_graph.items():
            missing_deps = deps - all_columns
            if missing_deps:
                errors.append(
                    f"Metric '{metric}' has unknown dependencies: {missing_deps}"
                )

        is_valid = len(errors) == 0
        return is_valid, errors
