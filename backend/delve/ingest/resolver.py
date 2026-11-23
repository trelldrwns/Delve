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
