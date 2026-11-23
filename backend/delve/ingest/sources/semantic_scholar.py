"""Semantic Scholar batch enrichment: citation counts and external IDs for papers we hold."""

import json

from delve.core.settings import get_settings
from delve.ingest.resolver import normalise_arxiv, normalise_doi
from delve.ingest.schema import Parsed, authorship, work
from delve.ingest.sources.base import Connector
from delve.text.normalise import squash

API = "https://api.semanticscholar.org/graph/v1/paper/batch"
FIELDS = "externalIds,title,abstract,year,venue,citationCount,authors,url,openAccessPdf"
BATCH = 100  # the endpoint allows 500; smaller batches keep one failure cheap


class SemanticScholar(Connector):
    source = "semantic_scholar"
    rate = 1.0  # the free key's dedicated limit; the shared public pool may 429 (retried)
    max_wait = 120  # the keyless public pool 429s for minutes at a time

    def auth_headers(self) -> dict:
        key = get_settings().semantic_scholar_api_key
        return {"x-api-key": key} if key else {}

    def batch(self, ids: list[str]) -> None:
        """ids like 'DOI:10.1/x' or 'ARXIV:2401.01234'."""
        for i in range(0, len(ids), BATCH):
            self.request(
                "POST", API, params={"fields": FIELDS}, json_body={"ids": ids[i : i + BATCH]}
            )


def parse(raw: bytes) -> Parsed:
    works, auths = [], []
    for p in json.loads(raw):
        if not p or not p.get("paperId"):  # unknown IDs come back as null
            continue
        pid, ext = p["paperId"], p.get("externalIds") or {}
        works.append(
            work(
                source_id=pid,
                title=squash(p.get("title")) or "(untitled)",
                abstract=squash(p.get("abstract")),
                year=p.get("year"),
                venue=squash(p.get("venue")),
                doi=normalise_doi(ext.get("DOI")),
                arxiv_id=normalise_arxiv(ext.get("ArXiv")),
                s2_id=pid,
                url=p.get("url"),
                pdf_url=(p.get("openAccessPdf") or {}).get("url") or None,
                cited_by_count=p.get("citationCount") or 0,
            )
        )
        for i, a in enumerate(p.get("authors") or []):
            if a.get("name"):
                auths.append(authorship(pid, i, a["name"], a.get("authorId")))
    return works, auths, []
