"""
Storage service for PDF reports.

Supports local filesystem (default) or S3 when REPORT_S3_BUCKET is set.
"""

import logging
import io
from typing import Optional
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


def _get_storage_path() -> Path:
    """Get storage path from env; used when bucket_name is None (local mode)."""
    from src.app_config.environment import REPORTS_STORAGE_PATH
    return Path(REPORTS_STORAGE_PATH)


class S3Service:
    """Service for managing PDF reports (local storage or S3)."""

    def __init__(self, bucket_name: Optional[str]):
        self.bucket_name = bucket_name
        self.use_local_storage = bucket_name is None or bucket_name == ""

        if self.use_local_storage:
            self.local_storage_path = _get_storage_path()
            self.local_storage_path.mkdir(parents=True, exist_ok=True)
            logger.info(
                f"Initialized report storage (local) at: {self.local_storage_path}"
            )
        else:
            self.local_storage_path = None
            self._s3_client = None
            logger.info(f"Initialized report storage (S3) bucket: {bucket_name}")

    def _get_s3_client(self):
        """Lazy-init S3 client for S3 mode."""
        if self._s3_client is None:
            import boto3
            self._s3_client = boto3.client("s3")
        return self._s3_client

    def generate_signed_url(self, s3_key: str, expiration: int = 3600) -> str:
        """
        Generate a URL for downloading the file.
        Local mode: returns API_BASE_URL/local-files/{key}
        S3 mode: returns presigned URL
        """
        if self.use_local_storage:
            from src.app_config.environment import API_BASE_URL
            return f"{API_BASE_URL.rstrip('/')}/local-files/{s3_key}"
        client = self._get_s3_client()
        url = client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket_name, "Key": s3_key},
            ExpiresIn=expiration,
        )
        return url

    async def upload_pdf(self, pdf_content: bytes, s3_key: str) -> bool:
        """
        Save PDF content to storage (local or S3).

        Args:
            pdf_content: Binary PDF content
            s3_key: File path (relative to storage directory) or S3 key

        Returns:
            True if save successful, False otherwise
        """
        try:
            if self.use_local_storage:
                local_path = self.local_storage_path / s3_key
                local_path.parent.mkdir(parents=True, exist_ok=True)
                with open(local_path, "wb") as f:
                    f.write(pdf_content)
                logger.info(f"Successfully saved PDF to local storage: {local_path}")
            else:
                client = self._get_s3_client()
                client.put_object(
                    Bucket=self.bucket_name,
                    Key=s3_key,
                    Body=pdf_content,
                    ContentType="application/pdf",
                )
                logger.info(f"Successfully saved PDF to S3: {self.bucket_name}/{s3_key}")
            return True
        except Exception as e:
            logger.error(f"Failed to save PDF: {s3_key}, error: {e}")
            return False

    async def get_pdf_stream(self, s3_key: str) -> Optional[io.BytesIO]:
        """
        Get PDF content as a stream for download.

        Args:
            s3_key: File path (relative to storage directory) or S3 key

        Returns:
            BytesIO stream with PDF content, or None if not found/error
        """
        try:
            if self.use_local_storage:
                local_path = self.local_storage_path / s3_key
                if not local_path.exists():
                    logger.warning(f"PDF not found: {local_path}")
                    return None
                with open(local_path, "rb") as f:
                    pdf_content = f.read()
            else:
                client = self._get_s3_client()
                response = client.get_object(Bucket=self.bucket_name, Key=s3_key)
                pdf_content = response["Body"].read()
            return io.BytesIO(pdf_content)
        except Exception as e:
            logger.error(f"Failed to retrieve PDF: {s3_key}, error: {e}")
            return None

    async def delete_pdf(self, s3_key: str) -> bool:
        """
        Delete PDF from storage.

        Args:
            s3_key: File path or S3 key

        Returns:
            True if deletion successful, False otherwise
        """
        try:
            if self.use_local_storage:
                local_path = self.local_storage_path / s3_key
                if local_path.exists():
                    local_path.unlink()
                    logger.info(f"Deleted PDF from local storage: {local_path}")
            else:
                client = self._get_s3_client()
                client.delete_object(Bucket=self.bucket_name, Key=s3_key)
                logger.info(f"Deleted PDF from S3: {self.bucket_name}/{s3_key}")
            return True
        except Exception as e:
            logger.error(f"Failed to delete PDF: {s3_key}, error: {e}")
            return False

    async def pdf_exists(self, s3_key: str) -> bool:
        """
        Check if PDF exists in storage.

        Args:
            s3_key: File path or S3 key

        Returns:
            True if PDF exists, False otherwise
        """
        try:
            if self.use_local_storage:
                local_path = self.local_storage_path / s3_key
                return local_path.exists()
            else:
                client = self._get_s3_client()
                client.head_object(Bucket=self.bucket_name, Key=s3_key)
                return True
        except Exception:
            return False

    async def get_pdf_metadata(self, s3_key: str) -> Optional[dict]:
        """
        Get PDF metadata from storage.

        Args:
            s3_key: File path or S3 key

        Returns:
            Dictionary with metadata, or None if not found/error
        """
        try:
            if self.use_local_storage:
                local_path = self.local_storage_path / s3_key
                if not local_path.exists():
                    logger.warning(f"PDF not found: {local_path}")
                    return None
                stat = local_path.stat()
                return {
                    "size": stat.st_size,
                    "last_modified": datetime.fromtimestamp(stat.st_mtime),
                    "content_type": "application/pdf",
                    "metadata": {"storage_type": "local"},
                }
            else:
                client = self._get_s3_client()
                response = client.head_object(Bucket=self.bucket_name, Key=s3_key)
                return {
                    "size": response.get("ContentLength", 0),
                    "last_modified": response.get("LastModified"),
                    "content_type": response.get("ContentType", "application/pdf"),
                    "metadata": {"storage_type": "s3"},
                }
        except Exception as e:
            logger.error(f"Failed to get PDF metadata: {s3_key}, error: {e}")
            return None

    def generate_s3_key(self, user_id: int, date: str, job_id: int) -> str:
        """
        Generate standardized file path for report PDF.

        Args:
            user_id: User ID
            date: YYYY-MM
            job_id: Report job ID

        Returns:
            Standardized file path
        """
        return f"reports/{user_id}/{date}/report-{job_id}.pdf"


# Factory function for creating storage service
def create_s3_service(bucket_name: Optional[str]) -> S3Service:
    """Create S3Service instance. Pass REPORT_S3_BUCKET for S3 mode, None for local."""
    return S3Service(bucket_name=bucket_name)
