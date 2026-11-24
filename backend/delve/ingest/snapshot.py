"""Seed-corpus snapshot: every bronze object (raw response + sidecar) in one deterministic
tar.xz plus manifest.json, committed under data/snapshots/seed_corpus/ so anyone can rebuild
the corpus offline with `make seed SOURCE=snapshot`."""

import hashlib
import io
import json
import tarfile
from collections import Counter
from pathlib import Path

from delve.core.settings import get_settings
from delve.ingest.bronze import META_SUFFIX, Store, source_of

ARCHIVE, MANIFEST = "bronze.tar.xz", "manifest.json"


def write(store: Store, directory: Path) -> dict:
    bucket = get_settings().bronze_bucket
    directory.mkdir(parents=True, exist_ok=True)
    objects = []
    with tarfile.open(directory / ARCHIVE, "w:xz") as tar:
        for key in store.keys(bucket):
            if source_of(key) == "user":  # member submissions and synth plantings aren't seed data
                continue
            data = store.get(bucket, key)
            info = tarfile.TarInfo(key)
            info.size, info.mtime, info.mode = len(data), 0, 0o644  # mtime 0: byte-stable archive
            tar.addfile(info, io.BytesIO(data))
            objects.append(
                {"key": key, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
            )
    raw = [o["key"] for o in objects if not o["key"].endswith(META_SUFFIX)]
    manifest = {
        "responses_by_source": dict(sorted(Counter(source_of(k) for k in raw).items())),
        "objects": objects,
    }
    (directory / MANIFEST).write_text(json.dumps(manifest, indent=1) + "\n")
    return manifest


def restore(store: Store, directory: Path) -> int:
    """Upload snapshot objects missing from bronze, after checking each against the manifest."""
    bucket = get_settings().bronze_bucket
    expected = {
        o["key"]: o["sha256"] for o in json.loads((directory / MANIFEST).read_text())["objects"]
    }
    have = set(store.keys(bucket))
    added = 0
    with tarfile.open(directory / ARCHIVE, "r:xz") as tar:
        for member in tar:
            if not member.isfile() or member.name in have:
                continue
            data = tar.extractfile(member).read()
            if expected.get(member.name) != hashlib.sha256(data).hexdigest():
                raise ValueError(f"snapshot object {member.name} does not match the manifest")
            store.put(bucket, member.name, data)
            added += 1
    return added


def keys(directory: Path) -> list[str]:
    """The raw (non-sidecar) bronze keys the snapshot holds."""
    objects = json.loads((directory / MANIFEST).read_text())["objects"]
    return sorted(o["key"] for o in objects if not o["key"].endswith(META_SUFFIX))
