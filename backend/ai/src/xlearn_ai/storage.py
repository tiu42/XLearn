"""Object storage (S3 API) for the Content Worker. All of it blocks: call it from a thread."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from xlearn_ai.settings import get_settings


@lru_cache
def _client() -> Any:
    s = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=s.s3_endpoint_url,
        region_name=s.s3_region,
        aws_access_key_id=s.s3_access_key,
        aws_secret_access_key=s.s3_secret_key,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def download(key: str, target: Path) -> None:
    _client().download_file(get_settings().s3_bucket, key, str(target))


def upload(source: Path, key: str, mime_type: str) -> None:
    """A key is never written twice with other content, so browsers may keep it."""
    _client().upload_file(
        str(source),
        get_settings().s3_bucket,
        key,
        ExtraArgs={
            "ContentType": mime_type,
            "CacheControl": "private, max-age=31536000, immutable",
        },
    )


def abort_upload(key: str, upload_id: str) -> None:
    try:
        _client().abort_multipart_upload(
            Bucket=get_settings().s3_bucket, Key=key, UploadId=upload_id
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "NoSuchUpload":
            raise
