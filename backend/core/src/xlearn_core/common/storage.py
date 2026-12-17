"""Object storage (S3 API): signed URLs for browsers, uploads from the server."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config

from xlearn_core.settings import get_settings


@lru_cache
def _client(endpoint_url: str) -> Any:
    s = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        region_name=s.s3_region,
        aws_access_key_id=s.s3_access_key,
        aws_secret_access_key=s.s3_secret_key,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def signed_url(key: str) -> str:
    """Where a browser can read the file for a few hours. Computed here, without a request."""
    s = get_settings()
    # The signature covers the host, so it must be made for the address the browser uses.
    url: str = _client(s.s3_public_url or s.s3_endpoint_url).generate_presigned_url(
        "get_object", Params={"Bucket": s.s3_bucket, "Key": key}, ExpiresIn=s.s3_url_ttl_seconds
    )
    return url


def ensure_bucket() -> None:
    """Blocking. Local development only: elsewhere the bucket is part of the infrastructure."""
    s = get_settings()
    client = _client(s.s3_endpoint_url)
    if s.s3_bucket not in [b["Name"] for b in client.list_buckets()["Buckets"]]:
        client.create_bucket(Bucket=s.s3_bucket)


def upload(key: str, data: bytes, mime_type: str) -> None:
    """Blocking. A key is never written twice with other content, so browsers may keep it."""
    s = get_settings()
    _client(s.s3_endpoint_url).put_object(
        Bucket=s.s3_bucket,
        Key=key,
        Body=data,
        ContentType=mime_type,
        CacheControl="private, max-age=31536000, immutable",
    )
