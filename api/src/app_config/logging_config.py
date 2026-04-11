"""
Centralized logging configuration for the agent system.

This module provides standardized logging configuration with support for:
- Console and file output
- JSON structured logging for production
- Rotating file handlers
- Per-module log levels
"""
import logging
import logging.config
import os
from pathlib import Path


def setup_logging(
    log_level: str = os.getenv("LOG_LEVEL", "INFO"),
    log_dir: str = "logs",
    enable_json_logs: bool = False,
    enable_file_logs: bool = True,
):
    """
    Setup centralized logging configuration for the application.

    Args:
        log_level: Default log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_dir: Directory for log files
        enable_json_logs: Whether to enable JSON formatted logs
        enable_file_logs: Whether to enable file logging
    """
    # Create logs directory if it doesn't exist
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    # Get log level from environment or use default
    log_level = os.getenv("LOG_LEVEL", log_level).upper()

    # Base configuration
    config = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "detailed": {
                "format": "%(asctime)s | %(levelname)-8s | %(name)s | %(funcName)s:%(lineno)d | %(message)s",
                "datefmt": "%Y-%m-%d %H:%M:%S",
            },
            "simple": {
                "format": "%(asctime)s | %(levelname)-8s | %(message)s",
                "datefmt": "%H:%M:%S",
            },
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "formatter": "detailed",
                "level": log_level,
                "stream": "ext://sys.stdout",
            },
        },
        "loggers": {
            # Agent logging
            "src.agents": {
                "handlers": ["console"],
                "level": "DEBUG",
                "propagate": False,
            },
            # Database logging
            "src.db": {
                "handlers": ["console"],
                "level": log_level,
                "propagate": False,
            },
            # Services logging
            "src.services": {
                "handlers": ["console"],
                "level": log_level,
                "propagate": False,
            },
            # SQLAlchemy - reduce verbosity
            "sqlalchemy.engine": {
                "handlers": ["console"],
                "level": "WARNING",
                "propagate": False,
            },
            "sqlalchemy.pool": {
                "handlers": ["console"],
                "level": "WARNING",
                "propagate": False,
            },
            # DSPy - reduce verbosity
            "dspy": {
                "handlers": ["console"],
                "level": "WARNING",
                "propagate": False,
            },
            # HTTP clients - reduce verbosity
            "httpx": {
                "handlers": ["console"],
                "level": "WARNING",
                "propagate": False,
            },
            "httpcore": {
                "handlers": ["console"],
                "level": "WARNING",
                "propagate": False,
            },
            # PDF parsing - reduce verbosity
            "pdfminer": {
                "handlers": ["console"],
                "level": "WARNING",
                "propagate": False,
            },
        },
        "root": {
            "handlers": ["console"],
            "level": log_level,
        },
    }

    # Add file handlers if enabled
    if enable_file_logs:
        config["handlers"]["file"] = {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": str(log_path / "agents.log"),
            "maxBytes": 10 * 1024 * 1024,  # 10MB
            "backupCount": 5,
            "formatter": "detailed",
            "level": "DEBUG",
            "encoding": "utf-8",
        }

        # Add file handler to all loggers
        for logger_config in config["loggers"].values():
            if "file" not in logger_config["handlers"]:
                logger_config["handlers"].append("file")

        config["root"]["handlers"].append("file")

    # Add JSON logs if enabled (requires python-json-logger)
    if enable_json_logs:
        try:
            import pythonjsonlogger.jsonlogger

            config["formatters"]["json"] = {
                "()": "pythonjsonlogger.jsonlogger.JsonFormatter",
                "format": "%(asctime)s %(name)s %(levelname)s %(funcName)s %(lineno)d %(message)s",
            }

            config["handlers"]["json_file"] = {
                "class": "logging.handlers.RotatingFileHandler",
                "filename": str(log_path / "agents.json"),
                "maxBytes": 10 * 1024 * 1024,  # 10MB
                "backupCount": 5,
                "formatter": "json",
                "level": "DEBUG",
                "encoding": "utf-8",
            }

            # Add JSON handler to agent loggers only
            config["loggers"]["src.agents"]["handlers"].append("json_file")

        except ImportError:
            logging.warning(
                "python-json-logger not installed, skipping JSON logging. "
                "Install with: pip install python-json-logger"
            )

    # Apply configuration
    logging.config.dictConfig(config)

    # Log configuration
    root_logger = logging.getLogger()
    root_logger.info("=" * 80)
    root_logger.info("Logging system initialized")
    root_logger.info(f"  Log level: {log_level}")
    root_logger.info(f"  Log directory: {log_path.absolute()}")
    root_logger.info(f"  File logging: {enable_file_logs}")
    root_logger.info(f"  JSON logging: {enable_json_logs}")
    root_logger.info("=" * 80)


# Convenience function to get logger with proper naming
def get_logger(name: str) -> logging.Logger:
    """
    Get a logger with the given name.

    Args:
        name: Logger name (typically __name__)

    Returns:
        Configured logger instance
    """
    return logging.getLogger(name)
