"""
Load JSON config from local filesystem or S3.

Supports:
- Local paths: config/agent-config.json, ../config/agent-config.json
- S3 URIs: s3://bucket-name/path/to/config.json
"""

import json
import logging
from pathlib import Path
from typing import Union

logger = logging.getLogger(__name__)


def _parse_s3_uri(uri: str) -> tuple[str, str]:
    """Parse s3://bucket/key into (bucket, key)."""
    if not uri.startswith("s3://"):
        raise ValueError(f"Invalid S3 URI: {uri}")
    path = uri[5:]  # strip s3://
    if "/" not in path:
        raise ValueError(f"Invalid S3 URI (missing key): {uri}")
    bucket, key = path.split("/", 1)
    return bucket, key


def load_json_config(path: Union[str, Path]) -> dict:
    """
    Load JSON config from local path or S3 URI.

    Args:
        path: Local path (str or Path) or S3 URI (s3://bucket/key)

    Returns:
        Parsed JSON as dict

    Raises:
        FileNotFoundError: Local file not found
        ValueError: Invalid S3 URI or load error
    """
    path_str = str(path).strip()

    if path_str.startswith("s3://"):
        return _load_json_from_s3(path_str)
    return _load_json_from_file(path_str)


def _load_json_from_s3(uri: str) -> dict:
    """Fetch JSON from S3 and parse."""
    try:
        import boto3
    except ImportError as e:
        raise ImportError("boto3 required for S3 config loading. pip install boto3") from e

    bucket, key = _parse_s3_uri(uri)
    logger.info(f"Loading config from S3: s3://{bucket}/{key}")

    client = boto3.client("s3")
    response = client.get_object(Bucket=bucket, Key=key)
    body = response["Body"].read().decode("utf-8")
    return json.loads(body)


def _load_json_from_file(path: str) -> dict:
    """Load JSON from local filesystem."""
    config_file = Path(path)
    if not config_file.exists():
        raise FileNotFoundError(f"Config file not found: {path}")

    with open(config_file, "r", encoding="utf-8") as f:
        return json.load(f)
