"""
Real TimescaleDB integration tests using unittest framework with the SelectiveDataService.

This test suite validates that:
1. The SelectiveDataService correctly handles dependency resolution
2. Only minimal required sensors are loaded from TimescaleDB
3. The computation pipeline works with real data
4. The unified month-based API works correctly
"""

import unittest
import logging
import os
import sys
import pandas as pd
from datetime import datetime, timedelta, date
from typing import List, Dict, Any, Set
from sqlalchemy import create_engine, text

import pytest

# Add parent directories to path for imports
sys.path.append(os.path.join(os.path.dirname(__file__), "..", ".."))

from src.app_config.environment import TIMESCALE_CONNECTION_STRING
from src.services.timescale.metric_service import MetricService


def _sync_db_url(url: str) -> str:
    """Convert asyncpg URL to sync (psycopg2) for sync SQLAlchemy operations."""
    return url.replace("postgresql+asyncpg", "postgresql+psycopg2")

# Set up logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


@pytest.mark.integration
class TestTimescaleDBIntegration(unittest.TestCase):
    """Test suite for real TimescaleDB integration using SelectiveDataService."""

    @classmethod
    def setUpClass(cls):
        """Set up test suite with SelectiveDataService."""
        logger.info("Setting up TimescaleDB test suite...")

        # Validate connection string
        if not TIMESCALE_CONNECTION_STRING:
            raise unittest.SkipTest(
                "TIMESCALE_CONNECTION_STRING not found in environment"
            )

        logger.info("Initializing MetricService...")

        # Use sync URL - MetricService/timescale_loader use sync SQLAlchemy
        sync_url = _sync_db_url(TIMESCALE_CONNECTION_STRING)
        cls.metrics_service = MetricService(db_url=sync_url)

        # Use datetime object for test month
        cls.test_month = datetime(2025, 8, 1)

        logger.info(f"Test month: {cls.test_month.strftime('%Y-%m')}")

    def test_01_database_connectivity(self):
        """Test basic database connectivity and table structure."""
        logger.info("Testing database connectivity...")

        try:
            sync_url = _sync_db_url(TIMESCALE_CONNECTION_STRING)
            engine = create_engine(sync_url)

            # Test connection
            with engine.connect() as conn:
                result = conn.execute(text("SELECT 1"))
                self.assertEqual(
                    result.fetchone()[0], 1, "Basic database connection failed"
                )

                # Check for expected tables (sqlt_data_1_YYYY_MM format)
                expected_table = f"public.sqlt_data_1_2025_08"

                table_check = conn.execute(
                    text(
                        f"""
                    SELECT EXISTS (
                        SELECT FROM information_schema.tables 
                        WHERE table_schema = 'public' 
                        AND table_name = 'sqlt_data_1_2025_08'
                    )
                """
                    )
                )

                table_exists = table_check.fetchone()[0]
                logger.info(f"Table {expected_table} exists: {table_exists}")

                if table_exists:
                    # Sample data check
                    sample_check = conn.execute(
                        text(f"SELECT COUNT(*) FROM {expected_table} LIMIT 1")
                    )
                    count = sample_check.fetchone()[0]
                    self.assertGreaterEqual(count, 0, "Table should be accessible")

            logger.info("Database connectivity test passed")

        except Exception as e:
            self.fail(f"Database connectivity test failed: {e}")

    def test_02_service_initialization(self):
        """Test that the SelectiveDataService initializes correctly."""
        logger.info("Testing service initialization...")

        # Test getting available items
        available_items = self.metrics_service.get_available_items()

        self.assertIsInstance(available_items, dict, "Available items should be a dict")
        self.assertIn("sensors", available_items, "Should have sensors category")
        self.assertIn("metrics", available_items, "Should have metrics category")

        sensors = available_items["sensors"]
        metrics = available_items["metrics"]

        self.assertGreater(len(sensors), 0, "Should have some sensors available")
        self.assertGreater(
            len(metrics), 0, "Should have some calculated metrics available"
        )

        logger.info(f"Available sensors: {len(sensors)}, metrics: {len(metrics)}")

    def test_03_item_validation(self):
        """Test item validation functionality."""
        logger.info("Testing item validation...")

        # Test with a mix of valid and invalid items
        test_items = ["RO A Feed Flow", "RO_A_Recovery_Hourly", "NonExistentItem"]

        validation_result = self.metrics_service.validate_items(test_items)

        self.assertIn("valid", validation_result, "Should have valid items")
        self.assertIn("invalid", validation_result, "Should have invalid items")

        valid_items = validation_result["valid"]
        invalid_items = validation_result["invalid"]

        self.assertIn("RO A Feed Flow", valid_items, "Direct sensor should be valid")
        self.assertIn(
            "RO_A_Recovery_Hourly", valid_items, "Calculated metric should be valid"
        )
        self.assertIn(
            "NonExistentItem", invalid_items, "Non-existent item should be invalid"
        )

    def test_04_item_info_retrieval(self):
        """Test item information retrieval."""
        logger.info("Testing item info retrieval...")

        # Test getting info for a sensor
        sensor_name = "RO A Feed Flow"
        sensor_info = self.metrics_service.get_item_info(sensor_name)

        self.assertIsNotNone(sensor_info, f"Should get info for sensor {sensor_name}")

        if sensor_info is not None:
            self.assertEqual(sensor_info["type"], "sensor", "Should identify as sensor")
            self.assertIn("tagId", sensor_info, "Sensor info should include tagId")

        # Test getting info for a calculated metric
        metric_name = "RO_A_Recovery_Hourly"
        metric_info = self.metrics_service.get_item_info(metric_name)

        self.assertIsNotNone(metric_info, f"Should get info for metric {metric_name}")

        if metric_info is not None:
            self.assertEqual(metric_info["type"], "metric", "Should identify as metric")
            self.assertIn(
                "expression", metric_info, "Metric info should include expression"
            )
            self.assertIn(
                "dependencies", metric_info, "Metric info should include dependencies"
            )

    def test_05_data_loading(self):
        """Test data loading for sensors and calculated metrics."""
        logger.info("Testing data loading...")

        # Test single sensor
        result = self.metrics_service.get_data(
            items=["RO A Feed Flow"], month=self.test_month
        )
        self.assertIn("data", result, "Result should contain data")
        self.assertIn("metadata", result, "Result should contain metadata")
        self.assertIn(
            "RO A Feed Flow", result["data"], "Requested sensor should be in data"
        )

        # Test calculated metric
        result = self.metrics_service.get_data(
            items=["RO_A_Recovery_Hourly"], month=self.test_month
        )
        self.assertIn(
            "RO_A_Recovery_Hourly",
            result["data"],
            "Requested calculated metric should be in data",
        )

        # Check that required sensor data was automatically loaded
        loaded_sensors = result["metadata"].get("loaded_sensors", [])
        self.assertGreater(
            len(loaded_sensors), 0, "Should have loaded some sensors automatically"
        )

        # Test mixed items
        items = ["RO A Feed Flow", "RO_A_Recovery_Hourly", "avg_RO_A_Recovery"]
        result = self.metrics_service.get_data(items=items, month=self.test_month)

        # Validate that all requested items are present
        for item in items:
            self.assertIn(
                item, result["data"], f"Requested item {item} should be in data"
            )

        # Check optimization - should not load duplicate sensors
        loaded_sensors = result["metadata"].get("loaded_sensors", [])
        unique_sensors = set(loaded_sensors)
        self.assertEqual(
            len(loaded_sensors),
            len(unique_sensors),
            "Should not load duplicate sensors",
        )

    def test_06_error_handling(self):
        """Test error handling for invalid inputs."""
        logger.info("Testing error handling...")

        # Test with empty items list
        result = self.metrics_service.get_data(items=[], month=self.test_month)
        self.assertIn("data", result, "Empty items list should be handled gracefully")
        self.assertEqual(
            len(result["data"]), 0, "Should return empty data for empty items"
        )

        # Test with non-existent items - should handle gracefully
        result = self.metrics_service.get_data(
            items=["NonExistentItem"], month=self.test_month
        )
        self.assertIn("data", result, "Non-existent items should be handled gracefully")

    @classmethod
    def tearDownClass(cls):
        """Clean up test suite."""
        logger.info("TimescaleDB integration test suite completed")


if __name__ == "__main__":
    unittest.main(verbosity=2, buffer=True)
