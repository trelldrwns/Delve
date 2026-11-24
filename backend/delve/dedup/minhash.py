"""Near-duplicate papers (MAIN_PROMPT §8.2 step 2): MinHash + LSH candidates, then a check.

shingles  word 3-grams of the normalised title + the first 300 characters of the abstract
MinHash   128 permutations (`datasketch`, fixed seed)
LSH       datasketch bands/rows for a target Jaccard of 0.7 (14 bands x 9 rows at 128 perms)
verify    estimated shingle Jaccard >= threshold; title word Jaccard >= 0.7, or one title wholly
          inside the other (a dropped subtitle); no conflicting numbers in the titles
          (editions: "Cancer statistics, 2019" vs "2018"); years within 1; and at least one
          shared author surname when both records list authors
"""

from collections.abc import Iterable
from dataclasses import dataclass, field

from datasketch import MinHash, MinHashLSH

from delve.dedup.names import UnionFind, norm

NUM_PERM, SEED = 128, 1
LSH_THRESHOLD = 0.7
VERIFY_THRESHOLD = 0.7  # on the MinHash estimate = the LSH target; swept by `delve.eval dedup`
TITLE_MIN = 0.7


def shingles(title: str, abstract: str | None, n: int = 3) -> set[str]:
    words = norm(f"{title} {(abstract or '')[:300]}").split()
    if len(words) < n:
        return {" ".join(words)} if words else set()
    return {" ".join(words[i : i + n]) for i in range(len(words) - n + 1)}


def title_sim(a: str, b: str) -> float:
    """Word Jaccard, or 1.0 when one title is the whole of the other plus a subtitle/prefix."""
    x, y = set(norm(a).split()), set(norm(b).split())
    if not x or not y:
        return 0.0
    short, long = sorted((x, y), key=len)
    if len(short) >= 3 and short <= long:
        return 1.0
    return len(x & y) / len(x | y)


def numbers_differ(a: str, b: str) -> bool:
    """'Cancer statistics, 2019' vs '... 2018': different editions, not duplicates."""
    x, y = ({w for w in norm(t).split() if w.isdigit()} for t in (a, b))
    return bool(x and y and x != y)


@dataclass
class Record:
    id: object
    title: str
    abstract: str | None = None
    year: int | None = None
    surnames: set[str] = field(default_factory=set)


def signatures(records: list[Record]) -> dict:
    sh = [[s.encode() for s in shingles(r.title, r.abstract)] for r in records]
    mhs = MinHash.bulk(sh, num_perm=NUM_PERM, seed=SEED)
    return {r.id: m for r, m in zip(records, mhs, strict=True)}


def candidate_pairs(records: list[Record], sigs: dict) -> set[tuple]:
    lsh = MinHashLSH(threshold=LSH_THRESHOLD, num_perm=NUM_PERM)
    for r in records:
        lsh.insert(r.id, sigs[r.id])
    pairs = set()
    for r in records:
        for other in lsh.query(sigs[r.id]):
            if other != r.id:
                pairs.add(tuple(sorted((r.id, other), key=str)))
    return pairs


def verify(a: Record, b: Record, jaccard: float, threshold: float = VERIFY_THRESHOLD) -> bool:
    if jaccard < threshold or title_sim(a.title, b.title) < TITLE_MIN:
        return False
    if numbers_differ(a.title, b.title):
        return False
    if a.year and b.year and abs(a.year - b.year) > 1:
        return False
    return not (a.surnames and b.surnames and not a.surnames & b.surnames)


def scored_pairs(records: list[Record]) -> list[tuple[object, object, float]]:
    """LSH candidates with their estimated shingle Jaccard (verification not applied)."""
    sigs = signatures(records)
    return [(a, b, sigs[a].jaccard(sigs[b])) for a, b in candidate_pairs(records, sigs)]


def duplicate_pairs(
    records: list[Record], threshold: float = VERIFY_THRESHOLD
) -> list[tuple[object, object]]:
    by_id = {r.id: r for r in records}
    return sorted(
        ((a, b) for a, b, j in scored_pairs(records) if verify(by_id[a], by_id[b], j, threshold)),
        key=lambda p: (str(p[0]), str(p[1])),
    )


def groups(pairs: Iterable[tuple]) -> list[set]:
    """Connected components of the duplicate pairs."""
    uf = UnionFind()
    for a, b in pairs:
        uf.union(a, b)
    return uf.groups()
