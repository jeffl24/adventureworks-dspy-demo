"""
Example initialization script showing how to set up logging for the application.

This file demonstrates how to initialize the logging system at application startup.
You can import and call setup_logging() in your main application entry point.
"""
import os
from src.app_config.logging_config import setup_logging


def initialize_application_logging():
    """
    Initialize logging for the application.

    This should be called once at application startup, before any other imports
    that might create loggers.
    """
    # Get configuration from environment variables or use defaults
    log_level = os.getenv("LOG_LEVEL", "INFO")
    log_dir = os.getenv("LOG_DIR", "logs")
    enable_json_logs = os.getenv("ENABLE_JSON_LOGS", "false").lower() == "true"
    enable_file_logs = os.getenv("ENABLE_FILE_LOGS", "true").lower() == "true"

    # Setup logging
    setup_logging(
        log_level=log_level,
        log_dir=log_dir,
        enable_json_logs=enable_json_logs,
        enable_file_logs=enable_file_logs,
    )


# Example usage in main.py or app.py:
#
# from src.app_config.init_logging_example import initialize_application_logging
#
# # Initialize logging first, before other imports
# initialize_application_logging()
#
# # Now import and use your application
# from src.agents.planner.planner import Planner
#
# # Your application code here...


if __name__ == "__main__":
    # Example: Initialize logging when this script is run directly
    initialize_application_logging()

    # Example: Create a logger and test it
    import logging
    logger = logging.getLogger(__name__)

    logger.debug("This is a debug message")
    logger.info("This is an info message")
    logger.warning("This is a warning message")
    logger.error("This is an error message")

    # Example: Test agent logging
    from src.agents.planner.sub_agents import ClarificationAgent

    logger.info("Creating ClarificationAgent to test agent logging...")
    agent = ClarificationAgent()
    logger.info("ClarificationAgent created successfully")
