"""Object storage (S3 API): signed URLs for browsers, uploads from the server."""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from typing import Any
from urllib.parse import quote

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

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


def signed_url(key: str, *, filename: str | None = None) -> str:
    """Where a browser can read the file for a few hours. Computed here, without a request.
    ``filename``: downloaded under that name rather than shown (an attachment)."""
    s = get_settings()
    params = {"Bucket": s.s3_bucket, "Key": key}
    if filename is not None:
        # RFC 6266: an ASCII fallback plus the UTF-8 name, for Vietnamese titles.
        plain = unicodedata.normalize("NFKD", filename).encode("ascii", "ignore").decode()
        plain = re.sub(r"[^A-Za-z0-9._ -]+", "", plain).strip() or "tai-lieu"
        params["ResponseContentDisposition"] = (
            f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(filename, safe='')}"
        )
    # The signature covers the host, so it must be made for the address the browser uses.
    url: str = _client(s.s3_public_url or s.s3_endpoint_url).generate_presigned_url(
        "get_object", Params=params, ExpiresIn=s.s3_url_ttl_seconds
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


def download(key: str) -> bytes:
    """Blocking. The bytes of a file the server stored itself."""
    s = get_settings()
    body = _client(s.s3_endpoint_url).get_object(Bucket=s.s3_bucket, Key=key)["Body"]
    data: bytes = body.read()
    return data


# ---------- Large uploads: the browser sends the parts itself (UC-16 2a)

PART_URL_TTL_SECONDS = 3600


def start_upload(key: str, mime_type: str) -> str:
    """Blocking. Opens a multipart upload; returns its id."""
    s = get_settings()
    answer = _client(s.s3_endpoint_url).create_multipart_upload(
        Bucket=s.s3_bucket, Key=key, ContentType=mime_type
    )
    upload_id: str = answer["UploadId"]
    return upload_id


def part_url(key: str, upload_id: str, part_number: int) -> str:
    """Where a browser can PUT one part for an hour. Computed here, without a request."""
    s = get_settings()
    url: str = _client(s.s3_public_url or s.s3_endpoint_url).generate_presigned_url(
        "upload_part",
        Params={
            "Bucket": s.s3_bucket,
            "Key": key,
            "UploadId": upload_id,
            "PartNumber": part_number,
        },
        ExpiresIn=PART_URL_TTL_SECONDS,
    )
    return url


def finish_upload(key: str, upload_id: str, size_bytes: int) -> bool:
    """Blocking. Puts the parts together; False when they do not add up to ``size_bytes``.
    Repeating it after it has worked is fine."""
    s = get_settings()
    client = _client(s.s3_endpoint_url)
    where = {"Bucket": s.s3_bucket, "Key": key}
    try:
        pages = client.get_paginator("list_parts").paginate(**where, UploadId=upload_id)
        parts = [part for page in pages for part in page.get("Parts", [])]
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "NoSuchUpload":
            raise
        parts = []
    if not parts:  # put together already, by a call whose answer got lost?
        try:
            return bool(client.head_object(**where)["ContentLength"] == size_bytes)
        except ClientError:
            return False
    if sum(part["Size"] for part in parts) != size_bytes:
        return False
    client.complete_multipart_upload(
        **where,
        UploadId=upload_id,
        MultipartUpload={
            "Parts": [{"PartNumber": p["PartNumber"], "ETag": p["ETag"]} for p in parts]
        },
    )
    return True


def abort_upload(key: str, upload_id: str) -> None:
    """Blocking. Throws away the parts sent so far."""
    s = get_settings()
    try:
        _client(s.s3_endpoint_url).abort_multipart_upload(
            Bucket=s.s3_bucket, Key=key, UploadId=upload_id
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "NoSuchUpload":
            raise
