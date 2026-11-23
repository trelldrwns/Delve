"""Text clean-up shared by ingestion, dedup and search."""

import html
import re
import unicodedata
from html.parser import HTMLParser


class _TextOnly(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in ("script", "style"):
            self._skip += 1
        elif tag in ("p", "br", "li", "div"):
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def squash(s: str | None) -> str | None:
    """Collapse whitespace; empty becomes None."""
    if s is None:
        return None
    s = re.sub(r"\s+", " ", s).strip()
    return s or None


def strip_html(s: str | None) -> str | None:
    if not s:
        return None
    p = _TextOnly()
    p.feed(s)
    p.close()
    return squash(html.unescape("".join(p.parts)))


def normalise_name(raw: str) -> str:
    """'Kumar, Anil' / 'Anil Kumar' / 'Ánil  Kumar' -> 'anil kumar'."""
    if "," in raw:
        last, _, first = raw.partition(",")
        raw = f"{first} {last}"
    s = unicodedata.normalize("NFKD", raw)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^\w\s]", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()
