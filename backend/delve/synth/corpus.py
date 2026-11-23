"""Planted corpus ground truth (MAIN_PROMPT §6.3), injected through the ingestion path.

Duplicates, author-name variants and homonym traps become one synthetic `user`-source bronze
object, then run through bronze -> silver -> Postgres exactly like real records. Only the
`different_source_id` duplicates carry a real identifier, so exact-ID canonicalisation catches
those at load time; the rest are left for MinHash + LSH and entity resolution (phase 5).
"""

import json
import random
from dataclasses import dataclass, field

from sqlalchemy import delete, exists, func, select, text
from sqlalchemy.orm import Session

from delve.core.settings import get_settings
from delve.db.models import (
    Author,
    AuthorAlias,
    IngestManifest,
    IngestRun,
    MemberAuthorLink,
    Paper,
    PaperAuthor,
    PaperSource,
)
from delve.ingest import pipeline
from delve.ingest.bronze import Store, write_bronze
from delve.synth.text import FIRST, LAST, name_variants

SOURCE = "user"
PREFIX = "user/2026/11/15/synth/"
BRONZE_KEY = PREFIX + "00000.json"  # fixed key: deterministic, and `clear` knows what to remove
FETCHED_AT = "2026-11-15T00:00:00+00:00"

DUP_MIX = (
    ("casing_punct", 0.20),
    ("subtitle_dropped", 0.15),
    ("subtitle_added", 0.15),
    ("preprint_title", 0.175),
    ("missing_doi", 0.175),
    ("different_source_id", 0.15),
)
SUBTITLES = (
    "A Survey",
    "An Empirical Study",
    "Evidence from India",
    "Extended Version",
    "Methods and Applications",
)
HOMONYM_TITLES = (
    "{Topic} in Indian higher education: a field study from {region}",
    "Revisiting {topic}: evidence from {region}",
    "A practitioner's view of {topic} in {region}",
    "{Topic} under resource constraints: lessons from {region}",
)
REGIONS = ("Karnataka", "Kerala", "Odisha", "Assam", "Punjab", "Gujarat", "Bihar", "Telangana")


@dataclass
class Planted:
    duplicates: list[dict] = field(default_factory=list)
    author_variants: list[dict] = field(default_factory=list)


def stable_key(source: str, source_id: str) -> str:
    return f"{source}:{source_id}"


# ---------- title variants ----------


def title_variant(kind: str, title: str, rng: random.Random) -> str:
    t = title.strip()
    if kind == "casing_punct":
        cased = rng.choice((t.lower(), t.title(), t.upper()))
        punct = rng.choice(
            (
                lambda s: s.replace(":", " -"),
                lambda s: s.replace("-", " "),
                lambda s: s.rstrip(".") + ".",
                lambda s: s.replace(" and ", " & "),
            )
        )
        out = punct(cased)
        return out if out != t else t.lower() + "."
    if kind == "subtitle_dropped":
        return t.split(":")[0].strip()
    if kind == "subtitle_added":
        return f"{t.rstrip('.')}: {rng.choice(SUBTITLES)}"
    if kind == "preprint_title":
        words = t.split()
        if len(words) >= 6:
            del words[rng.randrange(1, len(words) - 1)]
            return " ".join(words)
        return "Towards " + t[:1].lower() + t[1:]
    return t  # missing_doi, different_source_id: same title


# ---------- candidates ----------


def _candidates(db: Session) -> list[dict]:
    """Real OpenAlex papers with an abstract and 1-8 authors who all carry an OpenAlex ID."""
    papers = db.execute(
        select(
            Paper.id,
            Paper.title,
            Paper.abstract,
            Paper.year,
            Paper.venue,
            Paper.doi,
            Paper.arxiv_id,
            Paper.openalex_id,
        )
        .where(
            Paper.canonical,
            ~Paper.is_synthetic,
            Paper.kind == "paper",
            Paper.openalex_id.isnot(None),
            func.length(Paper.abstract) >= 200,
        )
        .order_by(Paper.openalex_id)
    ).all()
    auths: dict = {}
    for pid, _pos, raw, aid in db.execute(
        select(PaperAuthor.paper_id, PaperAuthor.position, PaperAuthor.raw_name, Author.openalex_id)
        .join(Author, Author.id == PaperAuthor.author_id)
        .order_by(PaperAuthor.paper_id, PaperAuthor.position)
    ):
        auths.setdefault(pid, []).append((raw, aid))
    out = []
    for p in papers:
        a = auths.get(p.id, [])
        if 1 <= len(a) <= 8 and all(aid for _, aid in a) and len(p.title.split()) >= 4:
            out.append({**p._asdict(), "authors": a})
    return out


def _top_topic(db: Session) -> dict:
    rows = db.execute(
        text(
            "select distinct on (pt.paper_id) pt.paper_id, t.slug, t.name, s.slug "
            "from paper_topics pt join topics t on t.id = pt.topic_id "
            "left join schools s on s.id = t.school_id "
            "order by pt.paper_id, pt.score desc, t.slug"
        )
    ).all()
    return {pid: (slug, name, school) for pid, slug, name, school in rows}


def _mix(n: int) -> list[str]:
    counts = [round(n * share) for _, share in DUP_MIX]
    counts[0] += n - sum(counts)
    return [k for (k, _), c in zip(DUP_MIX, counts, strict=True) for _ in range(c)]


# ---------- planting ----------


def build_records(
    db: Session, rng: random.Random, n_dups: int, n_variants: int, n_homonyms: int
) -> tuple[list[dict], Planted]:
    cands = _candidates(db)
    if len(cands) < n_dups + n_homonyms:
        raise SystemExit(f"need {n_dups + n_homonyms} candidate papers, corpus has {len(cands)}")
    picked = rng.sample(cands, n_dups)
    planted, records = Planted(), []
    variants_left = n_variants
    used_authors: set[str] = set()

    for i, (orig, kind) in enumerate(zip(picked, _mix(n_dups), strict=True), 1):
        if kind == "subtitle_dropped" and ":" not in orig["title"]:
            kind = "subtitle_added"
        if kind == "different_source_id" and not (orig["doi"] or orig["arxiv_id"]):
            kind = "missing_doi"
        sid = f"synth-dup-{i:03d}"
        rec = {
            "source_id": sid,
            "title": title_variant(kind, orig["title"], rng),
            "abstract": orig["abstract"],
            "year": orig["year"] - 1 if kind == "preprint_title" and orig["year"] else orig["year"],
            "venue": "arXiv" if kind == "preprint_title" else orig["venue"],
            "authors": [raw for raw, _ in orig["authors"]],
        }
        if kind == "different_source_id":  # same paper, another source's record: exact-ID match
            rec["doi"], rec["arxiv_id"] = orig["doi"], orig["arxiv_id"]
        records.append(rec)
        planted.duplicates.append(
            {
                "dup_paper_source_id": stable_key(SOURCE, sid),
                "true_canonical_id": stable_key("openalex", orig["openalex_id"]),
                "variant_type": kind,
                "dup_title": rec["title"],
                "original_title": orig["title"],
            }
        )
        # a merged record never writes authors (first source owns them), so no variants there
        if kind == "different_source_id":
            continue
        positions = list(range(len(orig["authors"])))
        rng.shuffle(positions)
        for k, pos in enumerate(positions):
            if variants_left <= 0 or rng.random() >= (1.0, 0.7, 0.4)[min(k, 2)]:
                break
            raw, aid = orig["authors"][pos]
            options = name_variants(raw)
            if not options:
                continue
            vtype = rng.choice(sorted(options))
            rec["authors"][pos] = options[vtype]
            used_authors.add(aid)
            variants_left -= 1
            planted.author_variants.append(
                {
                    "raw_name": options[vtype],
                    "source": SOURCE,
                    "true_author_id": stable_key("openalex", aid),
                    "source_id": sid,
                    "position": pos,
                    "variant_type": vtype,
                    "original_name": raw,
                }
            )

    # homonym traps: a different person who shares a real author's exact name, in another field
    topics = _top_topic(db)
    all_topics = sorted({v for v in topics.values()})
    dup_ids = {p["id"] for p in picked}
    pool = sorted(
        {
            (raw, aid, c["id"])
            for c in cands
            if c["id"] not in dup_ids
            for raw, aid in c["authors"]
            if aid not in used_authors
            and len(raw.split()) == 2
            and len(raw.split()[0]) >= 3
            and raw.replace(" ", "").isalpha()
        }
    )
    seen_names: set[str] = set()
    for i in range(1, n_homonyms + 1):
        fresh = [p for p in pool if p[0] not in seen_names]
        if not fresh:
            break
        raw, aid, pid = rng.choice(fresh)
        seen_names.add(raw)
        home = topics.get(pid, (None, None, None))[2]
        elsewhere = [t for t in all_topics if t[2] != home] or all_topics
        _, tname, _ = rng.choice(elsewhere)
        region = rng.choice(REGIONS)
        coauthors = [f"{rng.choice(FIRST)} {rng.choice(LAST)}" for _ in range(rng.randint(1, 2))]
        pos = rng.randrange(len(coauthors) + 1)
        names = [*coauthors[:pos], raw, *coauthors[pos:]]
        sid = f"synth-hom-{i:02d}"
        records.append(
            {
                "source_id": sid,
                "title": rng.choice(HOMONYM_TITLES).format(
                    topic=tname, Topic=tname[:1].upper() + tname[1:], region=region
                ),
                "abstract": (
                    f"We study {tname} using data collected across {rng.randint(4, 30)} "
                    f"institutions in {region}. Interviews and administrative records point to "
                    f"capacity, funding and training as the main constraints. We discuss "
                    f"implications for practice and future work on {tname}."
                ),
                "year": rng.choice((2024, 2025)),
                "venue": "Delve Working Papers",
                "authors": names,
            }
        )
        planted.author_variants.append(
            {
                "raw_name": raw,
                "source": SOURCE,
                "true_author_id": f"synth:homonym-{i:02d}",
                "source_id": sid,
                "position": pos,
                "variant_type": "homonym",
                "original_name": raw,
                "not_author_id": stable_key("openalex", aid),
            }
        )
    return records, planted


def plant(db: Session, store: Store, rng: random.Random, n_dups: int, n_variants: int,
          n_homonyms: int) -> Planted:  # fmt: skip
    records, planted = build_records(db, rng, n_dups, n_variants, n_homonyms)
    body = json.dumps({"synthetic": True, "records": records}, indent=1, sort_keys=True)
    meta = {"url": "synth://delve", "status": 200, "headers": {}, "fetched_at": FETCHED_AT}
    write_bronze(store, BRONZE_KEY, body.encode(), meta)
    pipeline.run(db, store, SOURCE, "full", lambda _run_id: [BRONZE_KEY])
    pipeline.finalize(db, store)
    return planted


def clear(db: Session, store: Store) -> None:
    """Remove every planted paper, source, alias and object, so `make synth` can rerun."""
    s = get_settings()
    run_ids = db.scalars(
        select(IngestManifest.run_id).where(IngestManifest.bronze_key.startswith(PREFIX))
    ).all()
    db.execute(delete(IngestManifest).where(IngestManifest.bronze_key.startswith(PREFIX)))
    db.execute(delete(IngestRun).where(IngestRun.id.in_([r for r in run_ids if r])))
    db.execute(delete(PaperSource).where(PaperSource.is_synthetic))
    db.execute(delete(Paper).where(Paper.is_synthetic))
    used = exists().where(
        PaperAuthor.author_id == AuthorAlias.author_id, PaperAuthor.raw_name == AuthorAlias.raw_name
    )
    db.execute(delete(AuthorAlias).where(AuthorAlias.source == SOURCE, ~used))
    db.execute(
        delete(Author).where(
            ~exists().where(PaperAuthor.author_id == Author.id),
            ~exists().where(AuthorAlias.author_id == Author.id),
            ~exists().where(MemberAuthorLink.author_id == Author.id),
        )
    )
    db.commit()
    store.remove_all(s.bronze_bucket, PREFIX)
    for entity in ("works", "authorships", "references"):
        store.remove_all(s.silver_bucket, f"{entity}/{PREFIX}")
