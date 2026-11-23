"""Member-submitted records (source `user`): one JSON object per bronze file,
{"synthetic": bool, "records": [{source_id, title, abstract, year, venue, doi, arxiv_id, url,
authors: [raw names]}]}. Name-only authors, so they resolve by alias like arXiv and RSS.
The synthetic generator plants its duplicates and author variants through this parser."""

import json

from delve.ingest.resolver import normalise_arxiv, normalise_doi
from delve.ingest.schema import Parsed, authorship, work
from delve.text.normalise import squash


def parse(raw: bytes) -> Parsed:
    body = json.loads(raw)
    synthetic = bool(body.get("synthetic"))
    works, auths = [], []
    for r in body["records"]:
        sid = r["source_id"]
        works.append(
            work(
                source_id=sid,
                kind=r.get("kind") or "paper",
                title=squash(r.get("title")) or "(untitled)",
                abstract=squash(r.get("abstract")),
                year=r.get("year"),
                venue=squash(r.get("venue")),
                doi=normalise_doi(r.get("doi")),
                arxiv_id=normalise_arxiv(r.get("arxiv_id")),
                url=r.get("url"),
                is_synthetic=synthetic,
            )
        )
        for i, name in enumerate(r.get("authors") or []):
            auths.append(authorship(sid, i, name))
    return works, auths, []
