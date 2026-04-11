import logging
import os

from fastapi import HTTPException

# NOTE: This module is slated for deletion in Phase 6 Task 6.4 (the demo no
# longer ships the reports pipeline). Until that task lands, keep a local
# default so the import chain stays healthy without dragging the stale
# API_BASE_URL setting back into settings.py.
_LOCAL_API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")

logger = logging.getLogger(__name__)


def create_signed_url(file_key: str) -> str:
    """
    Create a local file URL (replaces S3 signed URLs in local mode)
    @param file_key: key of the file (e.g. text_docs/SomeDoc.pdf)
    @return: string containing the local file URL
    """
    return f"{_LOCAL_API_BASE_URL.rstrip('/')}/local-files/{file_key}"


async def get_signed_url(file_path: str) -> dict:
    """Generate a local file URL for a document"""

    try:
        signed_url = create_signed_url(file_path)
    except Exception as e:
        logger.exception("Error creating local file URL")
        raise HTTPException(500, detail={"message": f"Error creating local file URL: {str(e)}"}) from e

    return {"key": file_path, "url": signed_url}
