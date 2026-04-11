"""
Simple and secure expression evaluation using simpleeval.
Provides safe computation capabilities for data analysis expressions.
"""

import pandas as pd
import numpy as np
from simpleeval import EvalWithCompoundTypes
from typing import Any, Dict, Optional
import ast
import operator
import fnmatch


class RestrictedSeries:
    """Wrapper for pandas Series that only allows basic safe operations."""

    def __init__(self, series: pd.Series):
        self._series = series

    def __getattr__(self, name):
        # Whitelist of safe Series properties (not methods)
        safe_properties = {
            # Basic properties only
            "shape",
            "size",
            "dtype",
            "name",
            "dt",  # Allow datetime accessor
        }

        if name not in safe_properties:
            raise AttributeError(f"Series property '{name}' is not allowed in sandbox")

        return getattr(self._series, name)

    # Explicit implementations of aggregation methods to ensure they work with pandas internals
    def mean(self):
        return self._series.mean()

    def sum(self):
        return self._series.sum()

    def count(self):
        return self._series.count()

    def std(self):
        return self._series.std()

    def min(self):
        return self._series.min()

    def max(self):
        return self._series.max()

    def median(self):
        return self._series.median()

    def rolling(self, window, min_periods=None):
        """Allow rolling window operations on series."""
        rolling_obj = self._series.rolling(window=window, min_periods=min_periods)
        return RestrictedRolling(rolling_obj)

    def fillna(self, value):
        """Fill NaN values with specified value."""
        return RestrictedSeries(self._series.fillna(value))

    def replace(self, to_replace, value):
        """Replace values in the series."""
        return RestrictedSeries(self._series.replace(to_replace, value))

    # Allow arithmetic operations
    def __add__(self, other):
        if isinstance(other, RestrictedSeries):
            return RestrictedSeries(self._series + other._series)
        return RestrictedSeries(self._series + other)

    def __sub__(self, other):
        if isinstance(other, RestrictedSeries):
            return RestrictedSeries(self._series - other._series)
        return RestrictedSeries(self._series - other)

    def __mul__(self, other):
        if isinstance(other, RestrictedSeries):
            return RestrictedSeries(self._series * other._series)
        return RestrictedSeries(self._series * other)

    def __truediv__(self, other):
        if isinstance(other, RestrictedSeries):
            return RestrictedSeries(self._series / other._series)
        return RestrictedSeries(self._series / other)

    # Reverse arithmetic operations for scalar op RestrictedSeries
    def __radd__(self, other):
        return RestrictedSeries(other + self._series)

    def __rsub__(self, other):
        return RestrictedSeries(other - self._series)

    def __rmul__(self, other):
        return RestrictedSeries(other * self._series)

    def __rtruediv__(self, other):
        return RestrictedSeries(other / self._series)

    def __rpow__(self, other):
        return RestrictedSeries(other**self._series)

    def __pow__(self, other):
        if isinstance(other, RestrictedSeries):
            return RestrictedSeries(self._series**other._series)
        return RestrictedSeries(self._series**other)

    def __abs__(self):
        return RestrictedSeries(abs(self._series))

    def __lt__(self, other):
        if isinstance(other, RestrictedSeries):
            return RestrictedSeries(self._series < other._series)
        return RestrictedSeries(self._series < other)

    def __le__(self, other):
        if isinstance(other, RestrictedSeries):
            return RestrictedSeries(self._series <= other._series)
        return RestrictedSeries(self._series <= other)

    def __gt__(self, other):
        if isinstance(other, RestrictedSeries):
            return RestrictedSeries(self._series > other._series)
        return RestrictedSeries(self._series > other)

    def __ge__(self, other):
        if isinstance(other, RestrictedSeries):
            return RestrictedSeries(self._series >= other._series)
        return RestrictedSeries(self._series >= other)

    def __eq__(self, other):
        if isinstance(other, RestrictedSeries):
            return RestrictedSeries(self._series == other._series)
        return RestrictedSeries(self._series == other)

    def __ne__(self, other):
        if isinstance(other, RestrictedSeries):
            return RestrictedSeries(self._series != other._series)
        return RestrictedSeries(self._series != other)

    # Bitwise operations for boolean logic
    def __or__(self, other):
        if isinstance(other, RestrictedSeries):
            return RestrictedSeries(self._series | other._series)
        return RestrictedSeries(self._series | other)

    def __and__(self, other):
        if isinstance(other, RestrictedSeries):
            return RestrictedSeries(self._series & other._series)
        return RestrictedSeries(self._series & other)

    def __xor__(self, other):
        if isinstance(other, RestrictedSeries):
            return RestrictedSeries(self._series ^ other._series)
        return RestrictedSeries(self._series ^ other)

    def __invert__(self):
        return RestrictedSeries(~self._series)

    def __repr__(self):
        return repr(self._series)

    def __str__(self):
        return str(self._series)


class RestrictedRolling:
    """Wrapper for pandas Rolling that only allows basic safe operations."""

    def __init__(self, rolling_obj):
        self._rolling = rolling_obj

    def mean(self):
        """Calculate rolling mean."""
        return RestrictedSeries(self._rolling.mean())

    def sum(self):
        """Calculate rolling sum."""
        return RestrictedSeries(self._rolling.sum())

    def std(self):
        """Calculate rolling standard deviation."""
        return RestrictedSeries(self._rolling.std())

    def min(self):
        """Calculate rolling minimum."""
        return RestrictedSeries(self._rolling.min())

    def max(self):
        """Calculate rolling maximum."""
        return RestrictedSeries(self._rolling.max())


class RestrictedDataFrame:
    """Wrapper for pandas DataFrame that only allows basic safe operations."""

    def __init__(self, df: pd.DataFrame):
        self._df = df

    def __getattr__(self, name):
        # DataFrame-specific whitelist - removed aggregations that belong on Series
        safe_methods = {
            # DataFrame-specific properties
            "columns",
            "index",
            "shape",
            "size",
            "dtypes",
            "groupby",  # Allow groupby operations
        }

        if name not in safe_methods:
            raise AttributeError(f"DataFrame method '{name}' is not allowed in sandbox")

        return getattr(self._df, name)

    def sum(self, axis=None, **kwargs):
        """Sum operation on DataFrame that returns RestrictedSeries for axis=1."""
        result = self._df.sum(axis=axis, **kwargs)
        if isinstance(result, pd.Series):
            return RestrictedSeries(result)
        elif isinstance(result, pd.DataFrame):
            return RestrictedDataFrame(result)
        else:
            return result

    def __getitem__(self, key):
        # Return RestrictedSeries instead of raw Series to prevent exploitation
        result = self._df[key]
        if isinstance(result, pd.Series):
            return RestrictedSeries(result)
        elif isinstance(result, pd.DataFrame):
            return RestrictedDataFrame(result)
        else:
            return result

    def __repr__(self):
        return repr(self._df)


def _safe_numpy_function(func):
    """
    Wrapper to make numpy functions work safely with RestrictedSeries objects.
    Unwraps RestrictedSeries to raw pandas Series, applies function, then rewraps if result is array-like.
    """

    def wrapper(*args, **kwargs):
        # Unwrap any RestrictedSeries arguments
        unwrapped_args = []
        for arg in args:
            if isinstance(arg, RestrictedSeries):
                unwrapped_args.append(arg._series)
            else:
                unwrapped_args.append(arg)

        # Apply the numpy function
        result = func(*unwrapped_args, **kwargs)

        # Safely handle different result types
        if isinstance(result, pd.Series):
            return RestrictedSeries(result)
        elif isinstance(result, np.ndarray):
            # Convert numpy arrays to pandas Series for consistency
            return RestrictedSeries(pd.Series(result))
        elif np.isscalar(result) or result is None or pd.isna(result):
            # Safe scalar types - numbers, None, NaN
            return result
        else:
            # Unknown type - raise exception for security
            raise RuntimeError(
                f"Unsafe result type {type(result)} from numpy function {func.__name__}"
            )

    return wrapper


# Downtime detection helper functions for RO plant analysis


def _get_integer_position(index, label):
    """
    Helper function to get integer position from index.get_loc() result.
    Handles cases where get_loc returns int, slice, or array.
    """
    loc_result = index.get_loc(label)

    if isinstance(loc_result, slice):
        # For slice, return the start position
        return loc_result.start if loc_result.start is not None else 0
    elif hasattr(loc_result, "__iter__") and not isinstance(loc_result, str):
        # For array-like results, return first position
        return int(loc_result[0]) if len(loc_result) > 0 else 0
    else:
        # For integer results
        return int(loc_result)


def rolling_consolidate(series, window_hours=2):
    """
    Consolidate temporally connected downtime periods within rolling window.

    When downtime periods are within window_hours of each other, they are merged
    into a single consolidated period for classification purposes.

    Args:
        series: RestrictedSeries of boolean downtime indicators
        window_hours: Rolling window size in hours for consolidation

    Returns:
        RestrictedSeries with consolidated downtime periods
    """
    if isinstance(series, RestrictedSeries):
        raw_series = series._series.copy()
    else:
        raw_series = series.copy()

    # Create result series initialized to False
    result = pd.Series(False, index=raw_series.index)

    # Convert to boolean if not already
    downtime_mask = raw_series.fillna(False).astype(bool)

    # If no downtime, return empty result
    if not downtime_mask.any():
        return RestrictedSeries(result)

    # Find all downtime periods (groups of consecutive True values)
    # Use diff to find start and end points of downtime periods
    downtime_changes = downtime_mask.astype(int).diff().fillna(0)
    downtime_starts = downtime_changes == 1
    downtime_ends = downtime_changes == -1

    # Handle case where series starts with downtime
    if len(downtime_mask) > 0 and downtime_mask.iloc[0]:
        downtime_starts.iloc[0] = True

    # Handle case where series ends with downtime
    if len(downtime_mask) > 0 and downtime_mask.iloc[-1]:
        downtime_ends.iloc[-1] = True

    # Get start and end indices for each downtime period
    start_indices = downtime_mask.index[downtime_starts]
    end_indices = downtime_mask.index[downtime_ends]

    # Create periods with correct end boundaries
    periods = []
    for i, start_idx in enumerate(start_indices):
        if i < len(end_indices):
            end_idx = end_indices[i]

            # Convert indices to positions for proper period definition
            start_pos = _get_integer_position(raw_series.index, start_idx)
            end_pos = _get_integer_position(raw_series.index, end_idx)

            # End position is the first False after True, so the actual downtime
            # ends at end_pos - 1 (last True position)
            actual_end_pos = end_pos - 1
            actual_end_idx = raw_series.index[actual_end_pos]

            periods.append((start_idx, actual_end_idx, start_pos, actual_end_pos))

    # Now consolidate periods that are within window_hours of each other
    if not periods:
        return RestrictedSeries(result)

    # Start with the first period
    consolidated_periods = [periods[0]]

    for current_start, current_end, current_start_pos, current_end_pos in periods[1:]:
        last_start, last_end, last_start_pos, last_end_pos = consolidated_periods[-1]

        # Calculate gap between end of last period and start of current period
        # Gap is measured from last True to current True (exclusive)
        gap_hours = current_start_pos - last_end_pos - 1

        if gap_hours <= window_hours:
            # Merge with previous period - extend the end to current period's end
            consolidated_periods[-1] = (
                last_start,
                current_end,
                last_start_pos,
                current_end_pos,
            )
        else:
            # Gap is too large - start new consolidated period
            consolidated_periods.append(
                (current_start, current_end, current_start_pos, current_end_pos)
            )

    # Apply consolidated periods to result
    for start_idx, end_idx, start_pos, end_pos in consolidated_periods:
        # Include from start_pos to end_pos (inclusive)
        result.iloc[start_pos : end_pos + 1] = True

    return RestrictedSeries(result)


def expand_maintenance(downtime_series, cip_series, buffer_hours=3):
    """
    Correlate CIP activity with downtime periods to identify maintenance.

    Expands CIP periods by buffer and marks overlapping downtime as maintenance.

    Args:
        downtime_series: RestrictedSeries of consolidated downtime periods
        cip_series: RestrictedSeries of CIP pump activity indicators
        buffer_hours: Hours to expand CIP activity periods

    Returns:
        RestrictedSeries indicating which downtime periods are maintenance
    """
    if isinstance(downtime_series, RestrictedSeries):
        downtime = downtime_series._series.copy()
    else:
        downtime = downtime_series.copy()

    if isinstance(cip_series, RestrictedSeries):
        cip = cip_series._series.copy()
    else:
        cip = cip_series.copy()

    # Initialize result as False
    maintenance_mask = pd.Series(False, index=downtime.index)

    # Convert CIP to boolean (any power > 0 indicates active)
    cip_active = cip.fillna(0) > 0

    # Expand CIP periods by buffer hours
    expanded_cip = cip_active.copy()

    # Find CIP active periods
    cip_changes = cip_active.astype(int).diff().fillna(0)
    cip_starts = cip_changes == 1
    cip_ends = cip_changes == -1

    # Handle edge cases
    if len(cip_active) > 0 and cip_active.iloc[0]:
        cip_starts.iloc[0] = True
    if len(cip_active) > 0 and cip_active.iloc[-1]:
        cip_ends.iloc[-1] = True

    # Expand each CIP period by buffer hours
    start_indices = cip_active.index[cip_starts]
    end_indices = cip_active.index[cip_ends]

    for i, start_idx in enumerate(start_indices):
        if i < len(end_indices):
            end_idx = end_indices[i]

            # Expand period by buffer hours
            start_pos = max(
                0, _get_integer_position(cip_active.index, start_idx) - buffer_hours
            )
            end_pos = min(
                len(cip_active) - 1,
                _get_integer_position(cip_active.index, end_idx) + buffer_hours,
            )

            expanded_cip.iloc[start_pos : end_pos + 1] = True

    # Mark downtime that overlaps with expanded CIP as maintenance
    maintenance_mask = downtime & expanded_cip

    return RestrictedSeries(maintenance_mask)


def mask_during_downtime(df, downtime_column, wildcard_patterns):
    """
    Apply np.nan masking to columns matching wildcard patterns during downtime.
    This function modifies the input dataframe in-place to ensure masking is applied
    to all downstream operations including chart rendering.

    Args:
        df: RestrictedDataFrame to mask (modified in-place)
        downtime_column: Name of column containing downtime boolean mask
        wildcard_patterns: List of wildcard patterns to match column names for masking

    Returns:
        RestrictedSeries indicating which rows had masking applied
    """
    if isinstance(df, RestrictedDataFrame):
        raw_df = df._df
    else:
        raw_df = df

    # Get downtime mask
    if downtime_column not in raw_df.columns:
        raise ValueError(f"Downtime column '{downtime_column}' not found in DataFrame")

    downtime_mask = raw_df[downtime_column].fillna(False).astype(bool)

    # Find columns that match any of the wildcard patterns
    columns_to_mask = []
    for pattern in wildcard_patterns:
        matching_cols = fnmatch.filter(raw_df.columns, pattern)
        columns_to_mask.extend(matching_cols)

    # Remove duplicates while preserving order
    columns_to_mask = list(dict.fromkeys(columns_to_mask))

    # Apply masking to matching columns during downtime periods
    for col in columns_to_mask:
        raw_df.loc[downtime_mask, col] = np.nan

    # Return indicator series showing which rows were masked
    return RestrictedSeries(downtime_mask)


def estimate_fractional_downtime(
    p25_series: RestrictedSeries,
    median_series: RestrictedSeries,
    p75_series: RestrictedSeries,
    p95_series: RestrictedSeries,
    down_threshold=0.1,
    threshold_is_minimum=False,
):
    """
    Estimate fractional downtime using percentile-based detection.

    Uses percentile positions to estimate what fraction of the hour
    had concerning values that indicate downtime or poor performance.

    Args:
        p25_series: RestrictedSeries with 25th percentile values
        median_series: RestrictedSeries with median (50th percentile) values
        p75_series: RestrictedSeries with 75th percentile values
        p95_series: RestrictedSeries with 95th percentile values (robust maximum)
        down_threshold: Threshold value for downtime detection
        threshold_is_minimum: If False (default), values below threshold indicate downtime.
                             If True, values at or above threshold indicate downtime (for clipping detection).

    Returns:
        RestrictedSeries with fraction of hour down (0.0 to 1.0)
    """
    # Extract underlying series
    p25_vals = p25_series._series.copy()
    median_vals = median_series._series.copy()
    p75_vals = p75_series._series.copy()
    p95_vals = p95_series._series.copy()

    # Initialize result series
    fractional_downtime = pd.Series(0.0, index=median_vals.index)

    # Percentile-based downtime estimation
    # If percentile X is below threshold, then (100-X)% of hour was likely down

    # Check each percentile level and estimate fraction
    for i in range(len(fractional_downtime)):
        if pd.isna(median_vals.iloc[i]):
            # No data for this hour
            fractional_downtime.iloc[i] = 0.0
            continue

        # Start with assumption of no downtime
        estimated_fraction = 0.0

        # Check percentiles from highest to lowest
        # Logic depends on whether we're looking for low values (default) or high values (clipping)
        if threshold_is_minimum:
            # For clipping detection: values >= threshold indicate downtime
            # If p25 (25th percentile) >= threshold, then ~75% of hour was clipped
            if pd.notna(p25_vals.iloc[i]) and p25_vals.iloc[i] >= down_threshold:
                estimated_fraction = 1.0
            # If median >= threshold, then ~50% of hour was clipped
            elif (
                pd.notna(median_vals.iloc[i]) and median_vals.iloc[i] >= down_threshold
            ):
                estimated_fraction = 0.75
            # If p75 >= threshold, then ~25% of hour was clipped
            elif pd.notna(p75_vals.iloc[i]) and p75_vals.iloc[i] >= down_threshold:
                estimated_fraction = 0.50
            # If p95 >= threshold, then ~5% of hour was clipped
            elif pd.notna(p95_vals.iloc[i]) and p95_vals.iloc[i] >= down_threshold:
                estimated_fraction = 0.25
            # ignore below 5%
        else:
            # Original logic: values < threshold indicate downtime
            # If p95 (95th percentile) < threshold, then just mark hour as down
            if pd.notna(p95_vals.iloc[i]) and p95_vals.iloc[i] < down_threshold:
                estimated_fraction = 1.0
            # If p75 < threshold, then ~75% of hour was down
            elif pd.notna(p75_vals.iloc[i]) and p75_vals.iloc[i] < down_threshold:
                estimated_fraction = 0.75
            # If median < threshold, then ~50% of hour was down
            elif pd.notna(median_vals.iloc[i]) and median_vals.iloc[i] < down_threshold:
                estimated_fraction = 0.50
            # If p25 < threshold, then ~25% of hour was down
            elif pd.notna(p25_vals.iloc[i]) and p25_vals.iloc[i] < down_threshold:
                estimated_fraction = 0.25
            # ignore below 25%

        fractional_downtime.iloc[i] = estimated_fraction

    return RestrictedSeries(fractional_downtime)


def extract_downtime_events(
    timestamp_series,
    maintenance_series,
    *ro_train_issues_series,
):
    """
    Extract discrete downtime events for reporting table.
    Creates individual events for any RO train downtime regardless of whether they occur at the same time.

    Args:
        timestamp_series: RestrictedSeries containing proper timestamps
        maintenance_series: RestrictedSeries indicating maintenance periods
        *ro_train_issues_series: Variable number of RestrictedSeries indicating RO train issues
                                 (trains will be labeled A, B, C, D, etc. in argument order)

    Returns:
        List of dictionaries with downtime event details
    """
    # Handle input series conversion
    if isinstance(timestamp_series, RestrictedSeries):
        timestamps = timestamp_series._series.copy()
    else:
        timestamps = timestamp_series.copy()

    if isinstance(maintenance_series, RestrictedSeries):
        maintenance = maintenance_series._series.copy()
    else:
        maintenance = maintenance_series.copy()

    # Convert all RO train series to raw pandas series
    ro_trains = []
    train_labels = []
    for i, train_series in enumerate(ro_train_issues_series):
        if isinstance(train_series, RestrictedSeries):
            ro_trains.append(train_series._series.copy())
        else:
            ro_trains.append(train_series.copy())

        # Generate train labels A, B, C, D, etc.
        train_labels.append(chr(ord("A") + i))

    if not ro_trains:
        return []  # No trains provided, return empty list

    events = []
    maintenance_mask = maintenance.fillna(False).astype(bool)

    # Process each train individually to create separate events
    for train_idx, (train_series, train_label) in enumerate(
        zip(ro_trains, train_labels)
    ):
        # Convert train issues to boolean mask (any downtime > 0)
        train_mask = train_series.fillna(0) > 0

        # Find start and end of downtime periods for this specific train
        train_changes = train_mask.astype(int).diff().fillna(0)
        train_starts = train_changes == 1
        train_ends = train_changes == -1

        # Handle edge cases
        if len(train_mask) > 0 and train_mask.iloc[0]:
            train_starts.iloc[0] = True
        if len(train_mask) > 0 and train_mask.iloc[-1]:
            train_ends.iloc[-1] = True

        start_indices = train_mask.index[train_starts]
        end_indices = train_mask.index[train_ends]

        # Create individual events for this train
        for i, start_idx in enumerate(start_indices):
            if i < len(end_indices):
                end_idx = end_indices[i]

                # Determine if this period overlaps with maintenance
                period_maintenance = maintenance_mask.loc[start_idx:end_idx].any()

                # Calculate actual downtime duration for this train
                # Sum fractional values if available, otherwise count hours
                if hasattr(train_series.loc[start_idx:end_idx], "sum"):
                    duration_hours = train_series.loc[start_idx:end_idx].sum()
                else:
                    # Fallback: count number of affected hours
                    duration_hours = train_mask.loc[start_idx:end_idx].sum()

                # Use proper timestamps from the timestamp series
                try:
                    start_timestamp = timestamps.iloc[
                        _get_integer_position(train_mask.index, start_idx)
                    ]
                    end_timestamp = timestamps.iloc[
                        _get_integer_position(train_mask.index, end_idx)
                    ]

                    # Ensure we have proper datetime objects
                    start_timestamp = pd.to_datetime(start_timestamp, utc=True)
                    end_timestamp = pd.to_datetime(end_timestamp, utc=True)

                except Exception as e:
                    # Fallback to string representation if timestamp lookup fails
                    start_timestamp = str(start_idx)
                    end_timestamp = str(end_idx)

                # Create individual event for this train
                event = {
                    "description": ("CIP" if period_maintenance else "Unknown"),
                    "train": train_label,
                    "start": start_timestamp,
                    "end": end_timestamp,
                    "total_hours": duration_hours,
                }
                events.append(event)

    return events


class Sandbox:
    """Simple and secure sandbox for expression evaluation using simpleeval."""

    def __init__(
        self,
        df: pd.DataFrame,
        constants: Optional[Dict] = None,
        params: Optional[Dict] = None,
    ):
        """
        Initialize sandbox with DataFrame and optional constants/params.

        Args:
            df: pandas DataFrame to make available as 'df' in expressions
            constants: Optional dictionary of constants
            params: Optional dictionary of parameters
        """
        # Build the names dictionary that will be available in expressions
        self.names = {
            "df": RestrictedDataFrame(df),
            # Safe mathematical functions
            "np": {
                "where": _safe_numpy_function(np.where),
                "exp": _safe_numpy_function(np.exp),
                "log": _safe_numpy_function(np.log),
                "nan": np.nan,
                "inf": np.inf,
                "isnan": _safe_numpy_function(np.isnan),
                "isinf": _safe_numpy_function(np.isinf),
                "abs": _safe_numpy_function(np.abs),
                "sqrt": _safe_numpy_function(np.sqrt),
                "power": _safe_numpy_function(np.power),
                "maximum": _safe_numpy_function(np.maximum),
                "minimum": _safe_numpy_function(np.minimum),
            },
            **(constants or {}),
            **(params or {}),
        }

        # Add custom functions to self.functions so simpleeval can find them during function calls
        self.functions = {
            "rolling_consolidate": rolling_consolidate,
            "expand_maintenance": expand_maintenance,
            "mask_during_downtime": mask_during_downtime,
            "extract_downtime_events": extract_downtime_events,
            "estimate_fractional_downtime": estimate_fractional_downtime,
        }

    def _safe_power(self, a, b):
        """Safe power operation that handles RestrictedSeries objects."""
        if isinstance(a, RestrictedSeries) or isinstance(b, RestrictedSeries):
            # Use the RestrictedSeries __pow__ methods which are already defined
            if isinstance(a, RestrictedSeries):
                return a.__pow__(b)
            else:
                return b.__rpow__(a)
        else:
            # For regular numbers, use the original simpleeval safe_power logic
            # but with more reasonable limits for mathematical calculations
            MAX_POWER = 100  # Allow reasonable mathematical powers
            if abs(a) > MAX_POWER or abs(b) > MAX_POWER:
                raise RuntimeError(
                    f"Power operation {a} ** {b} exceeds exponential limit"
                )
            return a**b

    def execute(self, expression: str) -> Any:
        """
        Execute expression in safe sandbox environment.

        Args:
            expression: String expression to evaluate

        Returns:
            Result of expression evaluation

        Raises:
            Exception: If expression evaluation fails
        """
        try:
            # Create a custom SimpleEval instance with our custom power operation
            evaluator = EvalWithCompoundTypes(
                names=self.names, functions=self.functions
            )

            # Override the power operator to handle RestrictedSeries
            evaluator.operators[ast.Pow] = self._safe_power

            return evaluator.eval(expression)
        except Exception as e:
            raise RuntimeError(f"Sandbox execution error: {e}") from e

    def validate_expression(self, expression: str) -> bool:
        """
        Validate that expression has valid syntax.

        Args:
            expression: String expression to validate

        Returns:
            True if expression is syntactically valid, False otherwise
        """
        try:
            compile(expression, "<sandbox>", "eval")
            return True
        except SyntaxError:
            return False
