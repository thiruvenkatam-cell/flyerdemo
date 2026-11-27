"""Private object storage. Files are never served from a public path.

- LocalStorage: development; files live outside any web root under STORAGE_LOCAL_PATH.
- S3Storage: S3-compatible (Cloudflare R2, AWS S3, MinIO). Bucket must be private.
Keys are random and never derived from user-supplied filenames (prevents path traversal).
"""
from __future__ import annotations

import os
import secrets
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import get_settings


def new_storage_key(prefix: str) -> str:
    now = datetime.now(timezone.utc)
    safe_prefix = "".join(c for c in prefix if c.isalnum() or c in "-_")[:30] or "doc"
    return f"{safe_prefix}/{now:%Y/%m}/{secrets.token_hex(16)}"


class StorageBackend:
    name = "base"

    def put(self, key: str, data: bytes, content_type: str) -> None:  # pragma: no cover
        raise NotImplementedError

    def open(self, key: str) -> Iterator[bytes]:  # pragma: no cover
        raise NotImplementedError

    def delete(self, key: str) -> None:  # pragma: no cover
        raise NotImplementedError

    def presigned_url(self, key: str, filename: str, content_type: str, seconds: int) -> str | None:
        return None

    def health(self) -> tuple[bool, str]:  # pragma: no cover
        raise NotImplementedError


class LocalStorage(StorageBackend):
    name = "local"

    def __init__(self, root: str) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root not in p.parents:
            raise ValueError("Invalid storage key")
        return p

    def put(self, key: str, data: bytes, content_type: str) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)
        os.chmod(p, 0o600)

    def open(self, key: str) -> Iterator[bytes]:
        with open(self._path(key), "rb") as f:
            while chunk := f.read(64 * 1024):
                yield chunk

    def delete(self, key: str) -> None:
        p = self._path(key)
        if p.exists():
            p.unlink()

    def health(self) -> tuple[bool, str]:
        return (os.access(self.root, os.W_OK), "local filesystem")


class S3Storage(StorageBackend):
    name = "s3"

    def __init__(self) -> None:
        import boto3

        s = get_settings()
        self.bucket = s.s3_bucket
        self.client = boto3.client(
            "s3", endpoint_url=s.s3_endpoint_url, region_name=s.s3_region,
            aws_access_key_id=s.s3_access_key_id, aws_secret_access_key=s.s3_secret_access_key,
        )

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)

    def open(self, key: str) -> Iterator[bytes]:
        obj = self.client.get_object(Bucket=self.bucket, Key=key)
        yield from obj["Body"].iter_chunks(64 * 1024)

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)

    def presigned_url(self, key: str, filename: str, content_type: str, seconds: int) -> str | None:
        safe = "".join(c for c in filename if c.isalnum() or c in "._- ")[:100] or "download"
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key, "ResponseContentDisposition": f'attachment; filename="{safe}"',
                    "ResponseContentType": content_type},
            ExpiresIn=seconds,
        )

    def health(self) -> tuple[bool, str]:
        try:
            self.client.head_bucket(Bucket=self.bucket)
            return True, "s3 bucket reachable"
        except Exception as e:  # noqa: BLE001
            return False, type(e).__name__


_backend: StorageBackend | None = None


def get_storage() -> StorageBackend:
    global _backend
    if _backend is None:
        s = get_settings()
        _backend = S3Storage() if s.storage_backend == "s3" else LocalStorage(s.storage_local_path)
    return _backend
