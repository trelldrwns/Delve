"""Member-submitted records (source `user`): one JSON object per bronze file,
{"synthetic": bool, "records": [{source_id, title, abstract, year, venue, doi, arxiv_id, url,
authors: [raw names]}]}. Name-only authors, so they resolve by alias like arXiv and RSS.
The synthetic generator plants its duplicates and author variants through this parser."""

import json
from html.parser import HTMLParser
from urllib.parse import urlsplit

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


class _Meta(HTMLParser):
    """Collects <title> and <meta name|property=... content=...> from a page head."""

    def __init__(self) -> None:
        super().__init__()
        self.meta: dict[str, str] = {}
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k.lower(): v or "" for k, v in attrs}
        if tag == "meta" and (name := (a.get("property") or a.get("name") or "").lower()):
            self.meta.setdefault(name, a.get("content", ""))
        self._in_title = tag == "title"

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data


def parse_page(raw: bytes, url: str) -> Parsed:
    """A member-pasted web page (kind=link): OpenGraph / meta tags only, never the full text."""
    p = _Meta()
    p.feed(raw.decode("utf-8", errors="replace"))
    m = p.meta
    published = m.get("article:published_time") or m.get("citation_publication_date") or ""
    year = int(published[:4]) if published[:4].isdigit() else None
    host = urlsplit(url).hostname or url
    title = squash(m.get("og:title") or m.get("citation_title") or p.title) or host
    w = work(
        source_id=url,
        kind="link",
        title=title[:500],
        abstract=(squash(m.get("og:description") or m.get("description")) or None),
        year=year,
        venue=squash(m.get("og:site_name")) or host,
        doi=normalise_doi(m.get("citation_doi")),
        url=url,
    )
    authors = [authorship(url, 0, a)] if (a := squash(m.get("author") or "")) else []
    return [w], authors, []
