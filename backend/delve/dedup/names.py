"""Person-name parsing and union-find, shared by paper dedup and author entity resolution."""

import re
import unicodedata
from dataclasses import dataclass


def norm(s: str | None) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", s)).strip()


@dataclass(frozen=True)
class Name:
    full: str  # "anil kumar": given names then surname, accents and punctuation stripped
    surname: str
    given: tuple[str, ...]

    @property
    def block(self) -> str:
        """Blocking key: surname + first initial ('kumar a')."""
        return f"{self.surname} {self.given[0][0] if self.given else ''}".strip()


HONORIFICS = {"dr", "prof", "mr", "mrs", "ms", "sir"}


def parse_name(raw: str) -> Name:
    """'Kumar, Anil' / 'Anil Kumar' / 'A. Kumar' / 'ÁNIL KUMAR' -> surname 'kumar', given..."""
    if "," in raw:
        last, _, first = raw.partition(",")
        last_toks, given = norm(last).split(), tuple(norm(first).split())
        surname = last_toks[-1] if last_toks else ""
    else:
        toks = norm(raw).split()
        surname, given = (toks[-1], tuple(toks[:-1])) if toks else ("", ())
    given = tuple(g for g in given if g not in HONORIFICS)
    return Name(" ".join((*given, surname)).strip(), surname, given)


def initials_compatible(a: Name, b: Name) -> bool:
    """Given names agree position by position, where an initial matches any name it starts."""
    for x, y in zip(a.given, b.given, strict=False):
        if x == y:
            continue
        if (len(x) == 1 and y.startswith(x)) or (len(y) == 1 and x.startswith(y)):
            continue
        return False
    return True


class UnionFind:
    def __init__(self) -> None:
        self.parent: dict = {}

    def find(self, x):
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb, key=str)] = min(ra, rb, key=str)  # deterministic root

    def groups(self) -> list[set]:
        out: dict = {}
        for x in list(self.parent):
            out.setdefault(self.find(x), set()).add(x)
        return list(out.values())
