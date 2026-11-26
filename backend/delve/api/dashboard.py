"""Admin analytics dashboard (F9, MAIN_PROMPT §8.8).

Overview, Topics, Collaboration, Library and the drill-down read the DuckDB gold layer through
a read-only connection. Trends, Pipeline and Evaluation read the operational tables / result
files they are about (alerts and flags stay in `api/admin.py`, since they are written to).
"""

import json
import uuid
from collections.abc import Iterator
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any, Literal

import duckdb
import numpy as np
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from scipy.cluster.hierarchy import dendrogram
from sqlalchemy import select, text

from delve.api.common import TopicBrief
from delve.core.deps import AdminUser, Db
from delve.core.errors import ApiError
from delve.core.settings import get_settings
from delve.db.models import IngestRun, Topic, TopicDaily
from delve.trends import detect
from delve.trends.job import trend_scores
from delve.warehouse import build_gold

router = APIRouter(prefix="/admin", tags=["admin"])


def gold() -> Iterator[duckdb.DuckDBPyConnection]:
    con = build_gold.connect()
    if con is None:
        raise ApiError(503, "The warehouse isn't built yet. Run `make jobs JOBS=warehouse`.")
    try:
        yield con
    finally:
        con.close()


Gold = Annotated[duckdb.DuckDBPyConnection, Depends(gold)]


def rows(con: duckdb.DuckDBPyConnection, sql: str, params: list | None = None) -> list[dict]:
    cur = con.execute(sql, params or [])
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]


def scalar(con: duckdb.DuckDBPyConnection, sql: str, params: list | None = None) -> Any:
    return con.execute(sql, params or []).fetchall()[0][0]


def meta(con: duckdb.DuckDBPyConnection) -> dict:
    return {r["key"]: json.loads(r["value"]) for r in rows(con, "select * from gold_meta")}


def as_of(con: duckdb.DuckDBPyConnection) -> date:
    """The last day with activity: the synthetic university is a past window, so 'last 30
    days' means the 30 days up to the newest event, not up to the wall clock."""
    return scalar(con, "select coalesce(max(date_key), current_date) from fact_event")


class SchoolBrief(BaseModel):
    id: uuid.UUID
    slug: str
    name: str


def schools(con: duckdb.DuckDBPyConnection) -> list[SchoolBrief]:
    return [SchoolBrief(id=r["school_id"], slug=r["slug"], name=r["name"])
            for r in rows(con, "select * from dim_school order by name")]  # fmt: skip


def school_by_slug(con: duckdb.DuckDBPyConnection, slug: str) -> SchoolBrief:
    s = next((s for s in schools(con) if s.slug == slug), None)
    if s is None:
        raise ApiError(404, "School not found.")
    return s


# ---------- overview ----------


class Kpi(BaseModel):
    key: str
    label: str
    value: int
    previous: int  # the same window just before, for the delta


class OverviewWeek(BaseModel):
    week: date
    active: int
    posts: int
    comments: int
    saves: int
    searches: int
    questions: int


class OverviewOut(BaseModel):
    as_of: date
    built_at: str | None
    kpis: list[Kpi]
    weekly: list[OverviewWeek]


KPI_TYPES = {  # key -> (label, event type)
    "posts": ("Posts", "post_create"),
    "comments": ("Comments", "comment_create"),
    "saves": ("Saves", "save"),
    "searches": ("Searches", "search"),
    "questions": ("Assistant questions", "ask"),
}


@router.get("/overview")
def overview(con: Gold, _: AdminUser) -> OverviewOut:
    end = as_of(con)

    def window(days: int, back: int = 0) -> list:
        hi = end - timedelta(days=back)
        return [hi - timedelta(days=days - 1), hi]

    def active(days: int, back: int = 0) -> int:
        return scalar(con, "select count(distinct user_id) from fact_event "
                           "where date_key between ? and ?", window(days, back))  # fmt: skip

    def typed(t: str, back: int) -> int:
        return scalar(con, "select count(*) from fact_event where type = ? and date_key "
                           "between ? and ?", [t, *window(30, back)])  # fmt: skip

    kpis = [
        Kpi(key="active_7d", label="Active members · 7d", value=active(7),
            previous=active(7, 7)),
        Kpi(key="active_30d", label="Active members · 30d", value=active(30),
            previous=active(30, 30)),
        *[Kpi(key=k, label=f"{label} · 30d", value=typed(t, 0), previous=typed(t, 30))
          for k, (label, t) in KPI_TYPES.items()],
    ]  # fmt: skip
    weekly = rows(con, """
        select d.week, count(distinct f.user_id) as active,
               count(*) filter (f.type = 'post_create') as posts,
               count(*) filter (f.type = 'comment_create') as comments,
               count(*) filter (f.type = 'save') as saves,
               count(*) filter (f.type = 'search') as searches,
               count(*) filter (f.type = 'ask') as questions
        from fact_event f join dim_date d using (date_key) group by 1 order by 1
    """)  # fmt: skip
    return OverviewOut(as_of=end, built_at=meta(con).get("exported_at"), kpis=kpis,
                       weekly=[OverviewWeek(**w) for w in weekly])  # fmt: skip


# ---------- topics ----------


class TopicRow(BaseModel):
    topic: TopicBrief
    cluster_l1: int | None
    cluster_l1_label: str | None
    cluster_l2: int | None
    cluster_l2_label: str | None
    silhouette: float | None
    total: int
    cells: list[int]  # distinct members per week, aligned with `weeks`


class Dendrogram(BaseModel):
    icoord: list[list[float]]
    dcoord: list[list[float]]
    leaves: list[uuid.UUID]  # topic ids, left to right
    cut_l1: float | None  # a height between the k_l1 and k_l1-1 merges
    cut_l2: float | None


class ClusterStats(BaseModel):
    k_l1: int
    k_l2: int
    silhouette_l1: float | None
    silhouette_l2: float | None
    scores: dict[str, float]  # k -> silhouette


class TopicsOut(BaseModel):
    school: SchoolBrief | None
    schools: list[SchoolBrief]
    weeks: list[date]
    rows: list[TopicRow]
    clusters: ClusterStats
    dendrogram: Dendrogram | None


def _cut(z: np.ndarray, k: int) -> float | None:
    """A height that cuts the tree into k clusters: between merges n-k and n-k+1."""
    if k < 2 or k > len(z):
        return None
    return float((z[-k, 2] + z[-(k - 1), 2]) / 2)


@router.get("/topics")
def topics(con: Gold, _: AdminUser, school: str | None = None) -> TopicsOut:
    sch = school_by_slug(con, school) if school else None
    weeks = [r["week"] for r in rows(con, "select distinct week from dim_date order by 1")]
    wi = {w: i for i, w in enumerate(weeks)}
    cells = rows(con, "select topic_id, week, sum(members)::int as n from v_topic_school_week "
                      "where (? is null or school_id = ?) group by 1, 2",
                 [sch and str(sch.id)] * 2)  # fmt: skip
    grid: dict[uuid.UUID, list[int]] = {}
    for c in cells:
        grid.setdefault(c["topic_id"], [0] * len(weeks))[wi[c["week"]]] = c["n"]
    dims = rows(con, "select * from dim_topic order by slug")
    out = [
        TopicRow(topic=TopicBrief(id=t["topic_id"], slug=t["slug"], name=t["name"]),
                 cluster_l1=t["cluster_l1"], cluster_l1_label=t["cluster_l1_label"],
                 cluster_l2=t["cluster_l2"], cluster_l2_label=t["cluster_l2_label"],
                 silhouette=t["silhouette"], total=sum(grid.get(t["topic_id"], [])),
                 cells=grid.get(t["topic_id"], [0] * len(weeks)))
        for t in dims
    ]  # fmt: skip
    m = meta(con).get("clusters", {})
    stats = ClusterStats(k_l1=m.get("k_l1", 1), k_l2=m.get("k_l2", 1),
                         silhouette_l1=m.get("silhouette_l1"),
                         silhouette_l2=m.get("silhouette_l2"),
                         scores=m.get("scores", {}))  # fmt: skip
    link = rows(con, "select a, b, dist, size from topic_linkage order by step")
    z = np.array([list(r.values()) for r in link], float)
    dendro = None
    if len(z):
        # leaf order = the clustering's input order: topics with a cluster, by slug
        ids = [t["topic_id"] for t in dims if t["cluster_l1"] is not None]
        d = dendrogram(z, no_plot=True)
        dendro = Dendrogram(icoord=d["icoord"], dcoord=d["dcoord"],
                            leaves=[ids[i] for i in d["leaves"]],
                            cut_l1=_cut(z, stats.k_l1), cut_l2=_cut(z, stats.k_l2))  # fmt: skip
    return TopicsOut(school=sch, schools=schools(con), weeks=weeks,
                     rows=sorted(out, key=lambda r: (r.cluster_l1 or 0, -r.total)),
                     clusters=stats, dendrogram=dendro)  # fmt: skip


# ---------- collaboration ----------


class MapNode(BaseModel):
    id: uuid.UUID
    handle: str
    name: str
    school: str | None
    school_slug: str | None
    community: int | None
    pagerank: float | None
    x: float
    y: float


class MapEdge(BaseModel):
    a: uuid.UUID
    b: uuid.UUID
    weight: int


class CollaborationOut(BaseModel):
    kind: str | None
    kinds: dict[str, int]
    schools: list[SchoolBrief]
    matrix: list[list[int]]  # [actor school][target school], `schools` order
    cross_share: float  # interactions between different schools / all with both schools known
    nodes: list[MapNode]
    edges: list[MapEdge]
    communities: int


MAP_EDGES = 1200  # the strongest pairs only; the full graph is a hairball at this size


@router.get("/collaboration")
def collaboration(
    con: Gold, _: AdminUser, kind: Literal["reply", "upvote", "follow", "co_save"] | None = None
) -> CollaborationOut:
    sch = schools(con)
    si = {str(s.id): i for i, s in enumerate(sch)}
    matrix = [[0] * len(sch) for _ in sch]
    for r in rows(con, "select actor_school_id a, target_school_id b, sum(n)::int n "
                       "from v_cross_school where (? is null or kind = ?) group by 1, 2",
                  [kind, kind]):  # fmt: skip
        if r["a"] is not None and r["b"] is not None:
            matrix[si[str(r["a"])]][si[str(r["b"])]] = r["n"]
    total = sum(map(sum, matrix))
    same = sum(matrix[i][i] for i in range(len(sch)))
    kind_sql = "select kind, count(*)::int n from fact_interaction group by 1 order by 1"
    kinds = {r["kind"]: r["n"] for r in rows(con, kind_sql)}
    nodes = rows(con, """
        select u.user_id id, u.handle, u.name, s.name school, s.slug school_slug,
               u.community_id community,
               u.pagerank, u.x, u.y
        from dim_user u left join dim_school s using (school_id)
        where u.x is not null order by u.handle""")  # fmt: skip
    edges = rows(con, """
        select least(actor_id, target_id) a, greatest(actor_id, target_id) b, count(*)::int weight
        from fact_interaction where (? is null or kind = ?)
        group by 1, 2 order by weight desc, a, b limit ?""", [kind, kind, MAP_EDGES])  # fmt: skip
    return CollaborationOut(
        kind=kind, kinds=kinds, schools=sch, matrix=matrix,
        cross_share=(total - same) / total if total else 0.0,
        nodes=[MapNode(**n) for n in nodes], edges=[MapEdge(**e) for e in edges],
        communities=len({n["community"] for n in nodes if n["community"] is not None}),
    )  # fmt: skip


# ---------- library ----------


class PaperStat(BaseModel):
    id: uuid.UUID
    title: str
    year: int | None
    topic: str | None
    saves: int
    savers: int
    posts: int
    comments: int


class SourceMix(BaseModel):
    source: str
    papers: int


class Growth(BaseModel):
    day: date
    new: int
    total: int


class LibraryOut(BaseModel):
    papers: int
    most_saved: list[PaperStat]
    most_discussed: list[PaperStat]
    sources: list[SourceMix]
    growth: list[Growth]


_PAPER_STATS = """
select v.paper_id id, v.title, v.year, t.name topic, v.saves, v.savers, v.posts, v.comments
from v_paper_popularity v left join dim_topic t on t.topic_id = v.primary_topic_id
order by {order}, v.title limit 10
"""


@router.get("/library")
def library(con: Gold, _: AdminUser) -> LibraryOut:
    saved = rows(con, _PAPER_STATS.format(order="v.saves desc, v.discussion desc"))
    talked = rows(con, _PAPER_STATS.format(order="v.discussion desc, v.saves desc"))
    sources = rows(con, """
        select s.source, count(*)::int papers
        from dim_paper p, unnest(string_split(p.sources, ',')) s(source)
        where p.canonical group by 1 order by 2 desc""")  # fmt: skip
    growth = rows(con, """
        select first_seen as "day", count(*)::int as "new",
               (sum(count(*)) over (order by first_seen))::int as total
        from dim_paper where canonical group by 1 order by 1""")  # fmt: skip
    return LibraryOut(
        papers=scalar(con, "select count(*) from dim_paper where canonical"),
        most_saved=[PaperStat(**p) for p in saved],
        most_discussed=[PaperStat(**p) for p in talked if p["posts"] + p["comments"]],
        sources=[SourceMix(**s) for s in sources], growth=[Growth(**g) for g in growth],
    )  # fmt: skip


# ---------- drill-down: university -> school -> topic -> member ----------


class Crumb(BaseModel):
    label: str
    school: str | None = None
    topic: str | None = None
    member: str | None = None


class DrillChild(BaseModel):
    key: str  # school slug | topic slug | member handle | event type (leaf)
    label: str
    sub: str | None
    events: int
    members: int


class DrillWeek(BaseModel):
    week: date
    events: int
    members: int


class DrillOut(BaseModel):
    level: str  # university | school | topic | member
    child_level: str | None  # what clicking a child adds: school | topic | member | None
    crumbs: list[Crumb]
    title: str
    events: int
    members: int
    weekly: list[DrillWeek]
    children: list[DrillChild]


@router.get("/drilldown")
def drilldown(
    con: Gold, _: AdminUser, school: str | None = None, topic: str | None = None,
    member: str | None = None,
) -> DrillOut:  # fmt: skip
    sch = school_by_slug(con, school) if school else None
    top = rows(con, "select topic_id, slug, name from dim_topic where slug = ?", [topic])
    if topic and not top:
        raise ApiError(404, "Topic not found.")
    mem = rows(con, "select user_id, handle, name, role from dim_user where handle = ?", [member])
    if member and not mem:
        raise ApiError(404, "Member not found.")
    t, m = (top[0] if top else None), (mem[0] if mem else None)

    where, params = ["true"], []
    for col, val in (("f.school_id", sch and str(sch.id)), ("f.topic_id", t and t["topic_id"]),
                     ("f.user_id", m and m["user_id"])):  # fmt: skip
        if val is not None:
            where.append(f"{col} = ?")
            params.append(str(val))
    cond = " and ".join(where)

    crumbs = [Crumb(label="University")]
    if sch:
        crumbs.append(Crumb(label=sch.name, school=sch.slug))
    if t:
        crumbs.append(Crumb(label=t["name"], school=school, topic=t["slug"]))
    if m:
        crumbs.append(Crumb(label=m["name"], school=school, topic=topic, member=m["handle"]))

    if m:
        level, child_level = "member", None
        children = rows(con, f"""
            select f.type key, replace(f.type, '_', ' ') label, null sub, count(*)::int events,
                   1 members from fact_event f where {cond} group by 1 order by 4 desc""",
                        params)  # fmt: skip
    elif t:
        level, child_level = "topic", "member"
        children = rows(con, f"""
            select u.handle key, u.name label, u.role sub, count(*)::int events, 1 members
            from fact_event f join dim_user u using (user_id) where {cond}
            group by all order by 4 desc, 1 limit 50""", params)  # fmt: skip
    elif sch:
        level, child_level = "school", "topic"
        children = rows(con, f"""
            select t.slug key, t.name label, t.cluster_l1_label sub, count(*)::int events,
                   count(distinct f.user_id)::int members
            from fact_event f join dim_topic t using (topic_id) where {cond}
            group by all order by 4 desc, 1""", params)  # fmt: skip
    else:
        level, child_level = "university", "school"
        children = rows(con, f"""
            select s.slug key, s.name label, null sub, count(*)::int events,
                   count(distinct f.user_id)::int members
            from fact_event f join dim_school s using (school_id) where {cond}
            group by all order by 4 desc, 1""", params)  # fmt: skip
    weekly = rows(con, f"""
        select d.week, count(*)::int events, count(distinct f.user_id)::int members
        from fact_event f join dim_date d using (date_key) where {cond} group by 1 order by 1""",
                  params)  # fmt: skip
    totals = rows(con, f"select count(*)::int events, count(distinct f.user_id)::int members "
                       f"from fact_event f where {cond}", params)[0]  # fmt: skip
    return DrillOut(level=level, child_level=child_level, crumbs=crumbs,
                    title=crumbs[-1].label, events=totals["events"], members=totals["members"],
                    weekly=[DrillWeek(**w) for w in weekly],
                    children=[DrillChild(**c) for c in children])  # fmt: skip


# ---------- trends (operational: topic_daily is rebuilt nightly by the trends job) ----------


class TrendTopic(BaseModel):
    topic: TopicBrief
    score: float
    series: list[int]  # distinct members per day, aligned with `days`


class TrendsOut(BaseModel):
    days: list[date]
    as_of: date | None  # the anchor day trending is measured on (newest day with real volume)
    threshold: float  # score a topic needs to trend
    trending: list[TrendTopic]
    rising: list[TrendTopic]  # highest scores still under the threshold, so an empty panel says why
    sketches: list[dict[str, Any]]  # Count-Min / HLL vs exact (eval/results/sketches.json)


TREND_DAYS = 60


@router.get("/trends")
def trends(db: Db, _: AdminUser) -> TrendsOut:
    last = db.scalar(select(TopicDaily.day).order_by(TopicDaily.day.desc()).limit(1))
    as_of, scores = trend_scores(db)
    hot = {t: v for t, v in scores.items() if v >= detect.TREND_MIN}
    near = {t: v for t, v in scores.items() if 0 < v < detect.TREND_MIN}
    if last is None:
        return TrendsOut(days=[], as_of=None, threshold=detect.TREND_MIN, trending=[], rising=[],
                         sketches=_sketches())  # fmt: skip
    days = [last - timedelta(days=TREND_DAYS - 1 - i) for i in range(TREND_DAYS)]
    di = {d: i for i, d in enumerate(days)}
    hot_ids = sorted(hot, key=lambda t: -hot[t])[:8]
    near_ids = sorted(near, key=lambda t: -near[t])[:4]
    ids = hot_ids + near_ids
    series = {t: [0] * len(days) for t in ids}
    q = select(TopicDaily.topic_id, TopicDaily.day, TopicDaily.members).where(
        TopicDaily.topic_id.in_(ids), TopicDaily.day >= days[0]
    )
    for t, d, n in db.execute(q):
        series[t][di[d]] = n
    names = {t.id: t for t in db.scalars(select(Topic).where(Topic.id.in_(ids)))}

    def out(t: uuid.UUID) -> TrendTopic:
        return TrendTopic(topic=TopicBrief(id=t, slug=names[t].slug, name=names[t].name),
                          score=scores[t], series=series[t])  # fmt: skip

    return TrendsOut(
        days=days,
        as_of=as_of,
        threshold=detect.TREND_MIN,
        trending=[out(t) for t in hot_ids],
        rising=[out(t) for t in near_ids],
        sketches=_sketches(),
    )


def _results() -> Path:
    return Path(get_settings().eval_dir) / "results"


def _sketches() -> list[dict]:
    p = _results() / "sketches.json"
    return json.loads(p.read_text())["table"] if p.exists() else []


# ---------- pipeline health ----------


class RunOut(BaseModel):
    id: uuid.UUID
    source: str
    mode: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    seconds: float | None
    fetched: int
    new: int
    updated: int
    unchanged: int
    failed: int
    error: str | None


class RagStats(BaseModel):
    questions: int
    by_provider: dict[str, int]
    abstained: float
    cached: float
    p50_ms: int | None
    p95_ms: int | None


class PipelineOut(BaseModel):
    runs: list[RunOut]
    warehouse: dict[str, Any]  # gold_meta: built time, silver read path, row counts, clusters
    rag: RagStats


@router.get("/pipeline")
def pipeline(db: Db, _: AdminUser, limit: int = 60) -> PipelineOut:
    runs = db.scalars(select(IngestRun).order_by(IngestRun.started_at.desc())
                      .limit(min(max(limit, 1), 300))).all()  # fmt: skip
    wh = {}
    if con := build_gold.connect():
        with con:
            wh = meta(con)
    rag = db.execute(
        text("""
        select count(*), coalesce(avg(abstained::int), 0), coalesce(avg(cached::int), 0),
               percentile_disc(0.5) within group (order by latency_ms),
               percentile_disc(0.95) within group (order by latency_ms)
        from rag_logs where user_id is not null""")
    ).one()  # members' questions, not eval rows
    providers = dict(db.execute(text(
        "select coalesce(provider, 'none'), count(*) from rag_logs where user_id is not null "
        "group by 1 order by 2 desc")).all())  # fmt: skip
    return PipelineOut(
        runs=[RunOut(id=r.id, source=r.source, mode=r.mode, status=r.status,
                     started_at=r.started_at, finished_at=r.finished_at,
                     seconds=(r.finished_at - r.started_at).total_seconds()
                     if r.finished_at else None,
                     fetched=r.fetched, new=r.new, updated=r.updated, unchanged=r.unchanged,
                     failed=r.failed, error=r.error) for r in runs],
        warehouse=wh,
        rag=RagStats(questions=rag[0], by_provider=providers, abstained=float(rag[1]),
                     cached=float(rag[2]), p50_ms=rag[3], p95_ms=rag[4]),
    )  # fmt: skip


# ---------- evaluation ----------


class EvalComponent(BaseModel):
    name: str
    meta: dict[str, Any]
    table: list[dict[str, Any]]


@router.get("/evaluation")
def evaluation(_: AdminUser) -> list[EvalComponent]:
    """Every headline table from `eval/results/summary.json` (regenerated by `make eval`)."""
    p = _results() / "summary.json"
    if not p.exists():
        return []
    return [EvalComponent(name=k, meta=v["meta"], table=v["table"])
            for k, v in json.loads(p.read_text()).items()]  # fmt: skip
