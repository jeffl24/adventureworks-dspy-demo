import logging

from fastapi import HTTPException

from src.app_config.environment import API_BASE_URL

logger = logging.getLogger(__name__)


def create_signed_url(file_key: str) -> str:
    """
    Create a local file URL (replaces S3 signed URLs in local mode)
    @param file_key: key of the file (e.g. text_docs/SomeDoc.pdf)
    @return: string containing the local file URL
    """
    return f"{API_BASE_URL.rstrip('/')}/local-files/{file_key}"


async def get_signed_url(file_path: str) -> dict:
    """Generate a local file URL for a document"""

    try:
        signed_url = create_signed_url(file_path)
    except Exception as e:
        logger.exception("Error creating local file URL")
        raise HTTPException(500, detail={"message": f"Error creating local file URL: {str(e)}"}) from e

    return {"key": file_path, "url": signed_url}
