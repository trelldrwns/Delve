"""RSS/Atom feeds from config/feeds.yaml. Conditional GET (ETag / Last-Modified) makes
unchanged feeds cost one 304 and nothing else."""

import time
from datetime import date

import feedparser
import httpx

from delve.ingest.resolver import normalise_doi
from delve.ingest.schema import Parsed, authorship, work
from delve.ingest.sources.base import Connector
from delve.text.normalise import squash, strip_html

MAX_ITEMS = 30  # newest items per feed; some feeds ship their whole archive (Hugging Face: 900+)
MAX_SUMMARY = 600  # headline use only: never store a full article
MIN_SUMMARY = 25  # shorter "summaries" are boilerplate (Google Research: ~18 chars)


class Rss(Connector):
    source = "rss"
    ext = "xml"
    rate = 1.0

    def fetch(
        self, url: str, etag: str | None = None, modified: str | None = None
    ) -> httpx.Response:
        headers = {}
        if etag:
            headers["If-None-Match"] = etag
        if modified:
            headers["If-Modified-Since"] = modified
        return self.request("GET", url, headers=headers)


def _date(st: time.struct_time | None) -> date | None:
    return date(st.tm_year, st.tm_mon, st.tm_mday) if st else None


def _summary(html: str | None) -> str | None:
    text = strip_html(html)
    if not text or len(text) < MIN_SUMMARY:
        return None
    if len(text) <= MAX_SUMMARY:
        return text
    return text[:MAX_SUMMARY].rsplit(" ", 1)[0] + " …"


def parse(raw: bytes) -> Parsed:
    feed = feedparser.parse(raw)
    venue = squash(feed.feed.get("title"))
    works, auths = [], []
    for e in feed.entries[:MAX_ITEMS]:
        sid = e.get("id") or e.get("link")
        if not sid or not e.get("title"):
            continue
        # summary first: MIT News, BAIR and The Conversation put the full article in content
        body = e.get("summary") or (e.content[0].value if e.get("content") else None)
        # dict.get: feedparser's own .get maps a missing `updated` to `published` (and warns)
        updated = _date(dict.get(e, "updated_parsed"))
        published = _date(dict.get(e, "published_parsed")) or updated
        works.append(
            work(
                source_id=sid,
                kind="article",
                title=strip_html(e.title) or "(untitled)",
                abstract=_summary(body),
                year=published.year if published else None,
                published=published,
                updated=updated,
                venue=venue,
                language=(feed.feed.get("language") or "")[:2].lower() or None,
                # journal feeds (PLOS, eLife) carry the DOI, so exact-ID dedup links them
                doi=normalise_doi(e.get("prism_doi") or e.get("dc_identifier") or sid),
                url=e.get("link"),
            )
        )
        for i, a in enumerate(e.get("authors") or []):
            if a.get("name"):
                auths.append(authorship(sid, i, a["name"]))
    return works, auths, []
