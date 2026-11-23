"""arXiv API (Atom). Polite use: at most one request every 3 seconds, one connection."""

from datetime import UTC, datetime

import feedparser

from delve.ingest.resolver import normalise_arxiv, normalise_doi
from delve.ingest.schema import Parsed, authorship, to_date, work
from delve.ingest.sources.base import Connector
from delve.text.normalise import squash

API = "https://export.arxiv.org/api/query"
PAGE = 100


class Arxiv(Connector):
    source = "arxiv"
    ext = "xml"
    rate = 1 / 5  # documented limit is 1 per 3 s, but the live API 429s at that pace
    timeout = 90.0  # slow under load: 30 s read timeouts killed the first live pull
    max_wait = 120

    def search(self, query: str, limit: int, since: str | None = None) -> int:
        """`query` is an arXiv search_query (e.g. 'cat:cs.LG'); `since` is YYYY-MM-DD."""
        if since:
            now = datetime.now(UTC)
            query = (
                f"({query}) AND submittedDate:[{since.replace('-', '')}0000 TO {now:%Y%m%d%H%M}]"
            )
        got = 0
        while got < limit:
            page = min(PAGE, limit - got)
            resp = self.request(
                "GET",
                API,
                params={
                    "search_query": query,
                    "start": got,
                    "max_results": page,
                    "sortBy": "submittedDate",
                    "sortOrder": "descending",
                },
            )
            n = len(feedparser.parse(resp.content).entries)
            got += n
            if n < page:  # short page: no more results
                break
        return got


def parse(raw: bytes) -> Parsed:
    works, auths = [], []
    for e in feedparser.parse(raw).entries:
        aid = normalise_arxiv(e.get("id"))
        if not aid:
            continue
        published = to_date(e.get("published"))
        pdf = next(
            (ln.href for ln in e.get("links", []) if ln.get("type") == "application/pdf"), None
        )
        works.append(
            work(
                source_id=aid,
                title=squash(e.get("title")) or "(untitled)",
                abstract=squash(e.get("summary")),
                year=published.year if published else None,
                published=published,
                updated=to_date(e.get("updated")),
                venue=squash(e.get("arxiv_journal_ref")) or "arXiv",
                language="en",
                doi=normalise_doi(e.get("arxiv_doi")),
                arxiv_id=aid,
                url=f"https://arxiv.org/abs/{aid}",
                pdf_url=pdf,
            )
        )
        for i, a in enumerate(e.get("authors", [])):
            if a.get("name"):
                auths.append(authorship(aid, i, a["name"]))
    return works, auths, []
