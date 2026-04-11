import asyncio
import os
import logging
import sys
import traceback
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator

import uvicorn

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.datastructures import State

from dotenv import load_dotenv


from src.db import apply_migrations_async, seed_db
from src.api import protected_routes
from src.api.response_models import MessageResponse
from src.app_config.environment import (
    CLIENT_APP_HOSTNAME,
    CORS_ALLOW_ORIGINS,
    DB_SEED_FILE_PATH,
    EC2_CLIENT_HOSTNAME,
    SKIP_MIGRATIONS,
    startup,
    ENABLE_FACT_SYSTEM,
    ENABLE_KNOWLEDGE_SYSTEM,
)
from src.services.report_startup import initialize_report_system, shutdown_report_system

load_dotenv()

# Initialize enhanced logging system
from src.app_config.logging_config import setup_logging

setup_logging(
    log_level=os.getenv("LOG_LEVEL", "INFO"),
    log_dir=os.getenv("LOG_DIR", "/home/worker/api/logs"),
    enable_file_logs=os.getenv("ENABLE_FILE_LOGS", "true").lower() == "true",
    enable_json_logs=os.getenv("ENABLE_JSON_LOGS", "false").lower() == "true",
)

logger = logging.getLogger(__name__)

# Configure third-party library log levels to reduce noise
lib_log_level = os.getenv("LIB_LOG_LEVEL", "DEBUG").upper()

# Common noisy third-party loggers
noisy_loggers = [
    "urllib3",
    "urllib3.connectionpool",
    "litellm",
    "requests",
    "asyncio",
    "LiteLLM",
    "httpcore",
    "sse_starlette",
    "httpx",
]

for lib_name in noisy_loggers:
    # Check for specific override first, then fall back to general LIB_LOG_LEVEL
    specific_level = os.getenv(
        f"{lib_name.upper().replace('.', '_')}_LOG_LEVEL", lib_log_level
    ).upper()
    logging.getLogger(lib_name).setLevel(specific_level)


class ExcludeStatusRouteFilter(logging.Filter):
    """Filter out successful access log entries for /status route (ALB health checks)

    Only filters out successful responses (2xx status codes) to /status.
    Error responses (4xx, 5xx) are preserved for debugging.
    """

    def filter(self, record):
        # Check if this is an access log record for /status route
        if hasattr(record, "getMessage"):
            message = record.getMessage()
            # Look for /status in the log message (handles various HTTP methods)
            if (
                '"/status' in message
                or '"GET /status' in message
                or '"HEAD /status' in message
            ):
                # Only filter out if it's a successful response (2xx status codes)
                # This preserves error logs for debugging
                if any(
                    status in message
                    for status in [
                        " 200 ",
                        " 201 ",
                        " 202 ",
                        " 203 ",
                        " 204 ",
                        " 205 ",
                        " 206 ",
                    ]
                ):
                    return False  # Filter out successful health check logs
                # Let error responses (4xx, 5xx) through for debugging
        return True  # Allow all other log entries


# Apply the filter to uvicorn's access logger to exclude /status route logs
access_logger = logging.getLogger("uvicorn.access")
access_logger.addFilter(ExcludeStatusRouteFilter())


@asynccontextmanager
async def on_startup_events(app: FastAPI) -> AsyncGenerator[None, None]:
    logger.info("Running startup code...")

    # Run DB migrations
    if not SKIP_MIGRATIONS:
        await apply_migrations_async()
        await seed_db(DB_SEED_FILE_PATH)

    await startup()

    # Initialize report system
    await initialize_report_system()

    # Initialize fact system embedding service if enabled
    if ENABLE_FACT_SYSTEM:
        from src.services.embedding_service import get_embedding_service

        embedding_service = get_embedding_service()
        await embedding_service.preload_model()

    # Initialize knowledge base system (background indexing)
    if ENABLE_KNOWLEDGE_SYSTEM:
        from src.services.knowledge_ingestion import startup_knowledge_indexing

        await startup_knowledge_indexing()

    logger.info("Startup code completed - Ready to serve requests.")
    yield

    # Teardown code
    logger.info("Shutting down...")
    await shutdown_report_system()
    logger.info("Shutdown completed.")


app = FastAPI(lifespan=on_startup_events)
app.state = State()

# Build CORS allow-origins list
if CORS_ALLOW_ORIGINS:
    allow_origins = [o.strip() for o in CORS_ALLOW_ORIGINS.split(",") if o.strip()]
else:
    allow_origins = [
        "https://dev.dracut.plant.topclear.ai",
        "https://qa.cabot.plant.topclear.ai",
        "http://localhost:3000",
        CLIENT_APP_HOSTNAME,
        EC2_CLIENT_HOSTNAME,
    ]
    # De-duplicate while preserving order
    seen = set()
    allow_origins = [o for o in allow_origins if o and not (o in seen or seen.add(o))]

# PyCharm issue - CORSMiddleware type is not recognized correctly
# noinspection PyTypeChecker
app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=[
        "Content-Type",
        "Authorization",
        "Accept",
        "Origin",
        "X-Requested-With",
        "Access-Control-Request-Method",
        "Access-Control-Request-Headers",
    ],
    expose_headers=["*"],
    max_age=3600,  # Cache preflight requests for 1 hour
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> None:
    logger.error(f"Exception occurred: {exc}")
    traceback.print_exc()


@app.get("/status", response_model=MessageResponse)
async def status() -> dict:
    return {"message": "UP"}


@app.get("/", response_model=MessageResponse)
async def root() -> dict:
    return {"message": "Hello VividWorld! version: 8"}


# add the protected routes to the app
app.include_router(protected_routes)


def run_local() -> None:
    """
    Run a local instance of the application.
    @return: None
    """

    # This is needed when running reload=False, as the reload option sets up the correct event loop config
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    uvicorn.run(
        "src.app:app",
        port=8000,
        host="127.0.0.1",
        log_level="debug",
        reload=False,
    )


if __name__ == "__main__":
    run_local()
