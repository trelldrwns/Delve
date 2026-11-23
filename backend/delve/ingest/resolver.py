"""Identifier parsers: DOI, arXiv ID, OpenAlex ID. Used by ingestion (exact-ID canonicalisation)
and by F3 "add by URL, DOI or arXiv ID" (phase 4 adds the network lookups)."""

import re

_DOI = re.compile(r"(10\.\d{4,9}/\S+)", re.I)
# new-style 2401.01234(v2) or old-style hep-th/9901001(v1)
_ARXIV = re.compile(r"(\d{4}\.\d{4,5}|[a-z\-]+(?:\.[A-Z]{2})?/\d{7})(v\d+)?", re.I)
_ARXIV_HOST = re.compile(r"arxiv\.org/(?:abs|pdf)/([^\s?#]+?)(?:\.pdf)?(?:[?#].*)?$", re.I)


def normalise_doi(s: str | None) -> str | None:
    """'https://doi.org/10.1000/ABC.' -> '10.1000/abc'."""
    if not s:
        return None
    m = _DOI.search(s.strip())
    return m.group(1).rstrip(".,;)").lower() if m else None


def normalise_arxiv(s: str | None) -> str | None:
    """'http://arxiv.org/abs/2401.01234v3' / 'arXiv:2401.01234' -> '2401.01234'."""
    if not s:
        return None
    s = s.strip()
    if m := _ARXIV_HOST.search(s):
        s = m.group(1)
    s = re.sub(r"^arxiv:", "", s, flags=re.I)
    m = _ARXIV.fullmatch(s)
    return m.group(1) if m else None


def normalise_openalex(s: str | None) -> str | None:
    """'https://openalex.org/W2741809807' -> 'W2741809807'."""
    if not s:
        return None
    m = re.search(r"([WAISCPFT]\d+)$", s.strip(), re.I)
    return m.group(1).upper() if m else None


def parse_identifier(s: str) -> tuple[str, str]:
    """Classify user input as ('doi'|'arxiv'|'url'|'unknown', value)."""
    s = s.strip()
    arxiv_like = "arxiv.org" in s.lower() or s.lower().startswith("arxiv:")
    if arxiv_like and (a := normalise_arxiv(s)):
        return "arxiv", a
    if doi := normalise_doi(s):
        return "doi", doi
    if a := normalise_arxiv(s):
        return "arxiv", a
    if re.match(r"https?://", s, re.I):
        return "url", s
    return "unknown", s


# ---------- F3 "add by URL, DOI or arXiv ID": network lookups ----------

PAGE_TIMEOUT = 5.0
PAGE_MAX_BYTES = 1_000_000
MAX_REDIRECTS = 3


class ResolveError(Exception):
    """A message that is safe to show the member."""


def _public_host(url: str) -> None:
    """Refuse URLs that point inside our network (SSRF guard): only public http(s) addresses."""
    import ipaddress
    import socket
    from urllib.parse import urlsplit

    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ResolveError("Only http and https links can be added.")
    try:
        infos = socket.getaddrinfo(parts.hostname, parts.port or 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise ResolveError("That link's site couldn't be found.") from None
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise ResolveError("That link points to a private address.")


def fetch_page(store, run_id: str, url: str, client=None) -> str:
    """GET a web page into bronze (raw, unchanged): 5 s timeout, 1 MB cap, redirects re-checked.
    shortcut: the host is checked before connecting, so DNS rebinding could still slip through;
    pin the resolved IP in the transport if this ever runs outside a laptop demo."""
    from datetime import UTC, datetime

    import httpx

    from delve.ingest.bronze import bronze_key, write_bronze
    from delve.ingest.sources.base import user_agent

    client = client or httpx.Client(timeout=PAGE_TIMEOUT, follow_redirects=False)
    for _ in range(MAX_REDIRECTS + 1):
        _public_host(url)
        with client.stream("GET", url, headers={"User-Agent": user_agent()}) as resp:
            if resp.is_redirect and "location" in resp.headers:
                url = str(resp.url.join(resp.headers["location"]))
                continue
            if resp.status_code >= 400:
                raise ResolveError(f"That page answered with HTTP {resp.status_code}.")
            if "html" not in resp.headers.get("content-type", "html"):
                raise ResolveError("That link isn't a web page.")
            body = b""
            for chunk in resp.iter_bytes():
                body += chunk
                if len(body) >= PAGE_MAX_BYTES:
                    body = body[:PAGE_MAX_BYTES]
                    break
            when = datetime.now(UTC)
            key = bronze_key("user", run_id, 1, "html", when)
            write_bronze(
                store,
                key,
                body,
                {
                    "source": "user",
                    "run_id": run_id,
                    "url": str(resp.url),
                    "status": resp.status_code,
                    "headers": {k: v for k, v in resp.headers.items() if k.lower() != "set-cookie"},
                    "fetched_at": when.isoformat(),
                },
            )
            return key
    raise ResolveError("That link redirects too many times.")


def find_existing(db, kind: str, value: str):
    """The canonical paper for an identifier, if the corpus already has it."""
    from sqlalchemy import or_, select

    from delve.db.models import Paper, PaperSource

    if kind == "doi":
        q = select(Paper).where(Paper.doi == value)
    elif kind == "arxiv":
        q = select(Paper).where(Paper.arxiv_id == value)
    else:
        q = select(Paper).where(
            or_(
                Paper.url == value,
                Paper.id.in_(
                    select(PaperSource.paper_id).where(
                        PaperSource.source == "user", PaperSource.source_id == value
                    )
                ),
            )
        )
    p = db.scalars(q.order_by(Paper.canonical.desc(), Paper.created_at)).first()
    while p is not None and p.merged_into:
        p = db.get(Paper, p.merged_into)
    return p


def resolve_identifier(db, text: str, store=None, client=None):
    """DOI -> OpenAlex, arXiv ID -> arXiv API, other URLs -> OpenGraph. The response goes to
    bronze and through the same silver -> canonicalise -> load path as ingestion, so a DOI the
    corpus already holds links to the existing paper instead of duplicating it."""
    import json
    import uuid

    import httpx
    from tenacity import wait_fixed

    from delve.core.settings import get_settings
    from delve.ingest import load, state
    from delve.ingest.bronze import get_store, meta_key
    from delve.ingest.load import Counts
    from delve.ingest.pipeline import process
    from delve.ingest.sources import arxiv, openalex

    kind, value = parse_identifier(text)
    if kind == "unknown":
        raise ResolveError("Paste a DOI, an arXiv ID or a link.")
    if kind == "url":
        value = value.split("#", 1)[0]
    if found := find_existing(db, kind, value):
        return found

    store = store or get_store()
    run_id = f"resolve-{uuid.uuid4().hex[:12]}"
    quick = wait_fixed(1)  # interactive: short retries, not the nightly backoff
    try:
        if kind == "doi":
            if not get_settings().openalex_api_key:
                raise ResolveError("DOI lookup needs the OpenAlex key, which isn't set.")
            oa = openalex.OpenAlex(store, run_id, client or httpx.Client(timeout=10), quick)
            oa.request("GET", openalex.API, params={"filter": f"doi:{value}", "per_page": 1})
            keys = oa.keys
        elif kind == "arxiv":
            ax = arxiv.Arxiv(store, run_id, client or httpx.Client(timeout=20), quick)
            ax.request("GET", arxiv.API, params={"id_list": value, "max_results": 1})
            keys = ax.keys
        else:
            keys = [fetch_page(store, run_id, value, client)]
    except httpx.HTTPError:
        raise ResolveError("Couldn't reach the source. Try again in a minute.") from None

    counts = Counts()
    process(db, store, keys, None, counts)
    if kind == "url":  # the record is keyed by the URL after redirects
        value = json.loads(store.get(get_settings().bronze_bucket, meta_key(keys[0])))["url"]
    paper = find_existing(db, kind, value)
    if paper is None:
        raise ResolveError("Couldn't find that item. Check the identifier and try again.")
    load.embed_missing(db)
    load.chunk_missing(db)
    load.assign_topics(db)
    state.mark_bm25_dirty(db)
    db.commit()
    return paper
