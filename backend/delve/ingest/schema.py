"""Explicit silver schemas. Parsers return plain dicts in these shapes."""

from datetime import date

import pyarrow as pa

WORKS = pa.schema(
    [
        ("source", pa.string()),
        ("source_id", pa.string()),
        ("kind", pa.string()),  # paper | article | link
        ("title", pa.string()),
        ("abstract", pa.string()),
        ("year", pa.int32()),
        ("published", pa.date32()),
        ("updated", pa.date32()),
        ("venue", pa.string()),
        ("language", pa.string()),
        ("doi", pa.string()),
        ("arxiv_id", pa.string()),
        ("openalex_id", pa.string()),
        ("s2_id", pa.string()),
        ("url", pa.string()),
        ("pdf_url", pa.string()),
        ("cited_by_count", pa.int32()),
        ("bronze_key", pa.string()),
        ("fetched_at", pa.timestamp("us", tz="UTC")),
        ("content_hash", pa.string()),
        ("is_synthetic", pa.bool_()),  # planted by the synthetic generator (phase 3)
    ]
)

AUTHORSHIPS = pa.schema(
    [
        ("source", pa.string()),
        ("source_id", pa.string()),
        ("position", pa.int32()),
        ("raw_name", pa.string()),
        ("author_ext_id", pa.string()),  # OpenAlex A-id or S2 authorId
        ("orcid", pa.string()),
    ]
)

REFERENCES = pa.schema([("source_id", pa.string()), ("cited_openalex_id", pa.string())])

Parsed = tuple[list[dict], list[dict], list[dict]]  # works, authorships, references


def work(**fields) -> dict:
    row = dict.fromkeys(WORKS.names)
    row.update(kind="paper", cited_by_count=0, is_synthetic=False)
    row.update(fields)
    return row


def authorship(source_id: str, position: int, raw_name: str, ext_id=None, orcid=None) -> dict:
    return {
        "source_id": source_id,
        "position": position,
        "raw_name": raw_name,
        "author_ext_id": ext_id,
        "orcid": orcid,
    }


def to_date(s: str | None) -> date | None:
    try:
        return date.fromisoformat(s[:10]) if s else None
    except ValueError:
        return None
