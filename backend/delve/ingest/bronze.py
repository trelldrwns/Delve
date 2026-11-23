"""Object storage (MinIO) and the bronze layer: raw responses, byte-for-byte, plus a sidecar.

Layout: bronze/{source}/{yyyy}/{mm}/{dd}/{run_id}/{n}.{json|xml} and {n}.meta.json
"""

import io
import json
from datetime import datetime
from functools import lru_cache

from minio import Minio
from minio.error import S3Error

from delve.core.settings import get_settings

META_SUFFIX = ".meta.json"


class Store:
    def __init__(self, client: Minio) -> None:
        self.client = client

    def ensure_bucket(self, bucket: str) -> None:
        if not self.client.bucket_exists(bucket_name=bucket):
            self.client.make_bucket(bucket_name=bucket)

    def put(
        self, bucket: str, key: str, data: bytes, content_type: str = "application/octet-stream"
    ):
        self.client.put_object(
            bucket_name=bucket,
            object_name=key,
            data=io.BytesIO(data),
            length=len(data),
            content_type=content_type,
        )

    def get(self, bucket: str, key: str) -> bytes:
        resp = self.client.get_object(bucket_name=bucket, object_name=key)
        try:
            return resp.read()
        finally:
            resp.close()
            resp.release_conn()

    def exists(self, bucket: str, key: str) -> bool:
        try:
            self.client.stat_object(bucket_name=bucket, object_name=key)
            return True
        except S3Error as e:
            if e.code in ("NoSuchKey", "NoSuchObject"):
                return False
            raise

    def keys(self, bucket: str, prefix: str = "") -> list[str]:
        objs = self.client.list_objects(bucket_name=bucket, prefix=prefix, recursive=True)
        return sorted(o.object_name for o in objs)

    def remove_all(self, bucket: str, prefix: str = "") -> None:
        for k in self.keys(bucket, prefix):
            self.client.remove_object(bucket_name=bucket, object_name=k)


@lru_cache
def get_store() -> Store:
    s = get_settings()
    client = Minio(
        s.minio_endpoint, access_key=s.minio_access_key, secret_key=s.minio_secret_key, secure=False
    )
    return Store(client)


def bronze_key(source: str, run_id: str, n: int, ext: str, when: datetime) -> str:
    return f"{source}/{when:%Y/%m/%d}/{run_id}/{n:05d}.{ext}"


def meta_key(key: str) -> str:
    return key.rsplit(".", 1)[0] + META_SUFFIX


def write_bronze(store: Store, key: str, body: bytes, meta: dict) -> None:
    bucket = get_settings().bronze_bucket
    ext = key.rsplit(".", 1)[-1]
    ctype = {"xml": "application/xml", "html": "text/html"}.get(ext, "application/json")
    store.put(bucket, key, body, ctype)
    store.put(bucket, meta_key(key), json.dumps(meta, indent=1, sort_keys=True).encode())


def bronze_objects(store: Store, prefix: str = "") -> list[str]:
    """Raw response keys (sidecars excluded), sorted, so replays are deterministic."""
    return [
        k for k in store.keys(get_settings().bronze_bucket, prefix) if not k.endswith(META_SUFFIX)
    ]


def source_of(key: str) -> str:
    return key.split("/", 1)[0]
