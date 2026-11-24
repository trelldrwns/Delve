"""silver -> gold: the DuckDB star schema (MAIN_PROMPT §5.3), read by the admin dashboard.

DuckDB reads silver Parquet straight from MinIO through `httpfs` (S3 API, path-style URLs).
If httpfs can't load (no extension cache and no internet), each silver file is mirrored to a
local temp dir and read from there instead; `gold_meta.silver_read` records which path ran.

The file is built next to the live one and swapped in with an atomic rename, so the API's
read-only connections never see a half-built warehouse. Every gold table is also written as
Parquet to `{warehouse}/gold/`.

Dimensions  dim_date, dim_school, dim_user, dim_topic, dim_paper
Facts       fact_event, fact_save, fact_post, fact_interaction (+ bridge_post_paper)
Views       v_topic_school_week, v_cross_school, v_paper_popularity, v_engagement_week
"""

import json
import logging
import os
import tempfile
from pathlib import Path

import duckdb

from delve.core.settings import get_settings
from delve.ingest.bronze import Store
from delve.warehouse.export_silver import ACTIVITY

log = logging.getLogger("delve.warehouse")

TABLES = (
    "dim_date", "dim_school", "dim_user", "dim_topic", "dim_paper",
    "fact_event", "fact_save", "fact_post", "fact_interaction", "bridge_post_paper",
)  # fmt: skip

GOLD_SQL = """
create table dim_school as
select id as school_id, name, slug from s_schools;

create table dim_topic as
select t.id as topic_id, t.slug, t.name, t.school_id,
       c.cluster_l1, c.cluster_l2, c.cluster_l1_label, c.cluster_l2_label,
       c.silhouette, coalesce(c.items, 0) as items
from s_topics t left join s_topic_clusters c on c.id = t.id;

create table dim_user as
select u.id as user_id, u.handle, u.name, u.role, u.school_id,
       date_trunc('month', u.created_at)::date as cohort_month, u.is_synthetic,
       u.community_id, u.pagerank, l.x, l.y
from s_users u left join s_member_layout l on l.user_id = u.id;

create table dim_paper as
with primary_topic as (
  select paper_id, arg_max(topic_id, score) as topic_id from s_paper_topics group by 1
), sources as (
  select paper_id, count(*) as source_count, string_agg(distinct source, ',' order by source)
         as sources from s_paper_sources group by 1
)
select p.id as paper_id, p.title, p.year, p.venue, p.kind, p.canonical, p.is_synthetic,
       p.cited_by_count, p.pagerank, pt.topic_id as primary_topic_id,
       coalesce(s.source_count, 0) as source_count, s.sources, p.created_at::date as first_seen
from s_papers p left join primary_topic pt on pt.paper_id = p.id
left join sources s on s.paper_id = p.id;

create table bridge_post_paper as
select distinct post_id, paper_id from s_post_attachments;

create temp table post_topic as
select post_id, min(topic_id) as topic_id from s_post_topics group by 1;

create table fact_event as
select e.id as event_id, e.ts::date as date_key, e.ts, e.user_id, u.school_id, e.type,
       e.entity_type, e.entity_id, e.is_synthetic,
       case when e.entity_type = 'paper' then p.primary_topic_id
            when e.entity_type = 'post' then pt.topic_id
            when e.entity_type = 'comment' then ct.topic_id
            when e.type = 'search' then st.topic_id end as topic_id
from s_events e
left join s_users u on u.id = e.user_id
left join dim_paper p on e.entity_type = 'paper' and p.paper_id = e.entity_id
left join post_topic pt on e.entity_type = 'post' and pt.post_id = e.entity_id
left join s_comments c on e.entity_type = 'comment' and c.id = e.entity_id
left join post_topic ct on ct.post_id = c.post_id
left join s_search_topics st on e.type = 'search' and st.query = e.query;

create table fact_save as
select s.id as save_id, s.created_at::date as date_key, s.user_id, u.school_id, s.paper_id,
       p.primary_topic_id as topic_id, s.in_collection, s.is_synthetic
from s_saves s left join s_users u on u.id = s.user_id
left join dim_paper p on p.paper_id = s.paper_id;

create table fact_post as
select p.id as post_id, p.created_at::date as date_key, p.author_id, u.school_id, p.type,
       pt.topic_id, p.comment_count, p.upvote_count, p.is_resolved, p.is_hidden,
       exists (select 1 from bridge_post_paper a where a.post_id = p.id) as has_paper,
       p.is_synthetic
from s_posts p left join s_users u on u.id = p.author_id
left join post_topic pt on pt.post_id = p.id;

create table fact_interaction as
with raw as (
  select c.author_id as actor_id, coalesce(pc.author_id, p.author_id) as target_id,
         'reply' as kind, c.created_at::date as date_key
  from s_comments c join s_posts p on p.id = c.post_id
  left join s_comments pc on pc.id = c.parent_id
  union all
  select v.user_id, coalesce(p.author_id, c.author_id), 'upvote', v.created_at::date
  from s_votes v
  left join s_posts p on v.target_type = 'post' and p.id = v.target_id
  left join s_comments c on v.target_type = 'comment' and c.id = v.target_id
  where v.value > 0
  union all
  select follower_id, followee_id, 'follow', created_at::date from s_follows
  union all
  select a.user_id, b.user_id, 'co_save', greatest(a.created_at, b.created_at)::date
  from s_saves a join s_saves b on a.paper_id = b.paper_id and a.user_id <> b.user_id
)
select r.actor_id, r.target_id, r.kind, r.date_key,
       ua.school_id as actor_school_id, ut.school_id as target_school_id
from raw r join s_users ua on ua.id = r.actor_id join s_users ut on ut.id = r.target_id
where r.actor_id <> r.target_id and ua.role <> 'admin' and ut.role <> 'admin';

create table dim_date as
with bounds as (
  select min(d) as lo, max(d) as hi from (
    select date_key as d from fact_event union all select date_key from fact_save
    union all select date_key from fact_post union all select date_key from fact_interaction)
)
select r::date as date_key, date_trunc('week', r)::date as week,
       date_trunc('month', r)::date as month, isodow(r) as weekday, strftime(r, '%a') as day_name
from bounds, range(coalesce(lo, current_date)::timestamp,
                   coalesce(hi, current_date)::timestamp + interval 1 day, interval 1 day) t(r);

create view v_topic_school_week as
select f.topic_id, f.school_id, d.week, count(*) as events, count(distinct f.user_id) as members
from fact_event f join dim_date d using (date_key)
where f.topic_id is not null group by all;

create view v_cross_school as
select actor_school_id, target_school_id, kind, count(*) as n
from fact_interaction group by all;

create view v_paper_popularity as
with saves as (select paper_id, count(*) as saves, count(distinct user_id) as savers
               from fact_save group by 1),
     talk as (select a.paper_id, count(distinct a.post_id) as posts,
                     sum(p.comment_count) as comments
              from bridge_post_paper a join fact_post p on p.post_id = a.post_id
              where not p.is_hidden group by 1)
select p.paper_id, p.title, p.year, p.primary_topic_id, p.sources,
       coalesce(s.saves, 0) as saves, coalesce(s.savers, 0) as savers,
       coalesce(t.posts, 0) as posts, coalesce(t.comments, 0) as comments,
       coalesce(t.posts, 0) + coalesce(t.comments, 0) as discussion
from dim_paper p left join saves s using (paper_id) left join talk t using (paper_id)
where p.canonical;

create view v_engagement_week as
select d.week, f.type, count(*) as events, count(distinct f.user_id) as members
from fact_event f join dim_date d using (date_key) group by all;
"""


def warehouse_path() -> Path:
    return Path(get_settings().warehouse_path)


def _sql_str(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def _httpfs_sources(con: duckdb.DuckDBPyConnection) -> dict[str, str]:
    s = get_settings()
    if not _installed(con):
        con.install_extension("httpfs")  # needs internet once; the Docker image pre-installs it
    con.load_extension("httpfs")
    con.execute(
        f"create or replace secret silver (type s3, key_id {_sql_str(s.minio_access_key)}, "
        f"secret {_sql_str(s.minio_secret_key)}, endpoint {_sql_str(s.minio_endpoint)}, "
        "url_style 'path', use_ssl false, region 'us-east-1')"
    ).fetchall()
    return {e: f"s3://{s.silver_bucket}/{e}/part-0.parquet" for e in ACTIVITY}


def _installed(con: duckdb.DuckDBPyConnection) -> bool:
    return bool(con.execute(
        "select installed from duckdb_extensions() where extension_name = 'httpfs'"
    ).fetchall()[0][0])  # fmt: skip


def _mirror_sources(store: Store, tmp: Path) -> dict[str, str]:
    bucket = get_settings().silver_bucket
    out = {}
    for e in ACTIVITY:
        p = tmp / f"{e}.parquet"
        p.write_bytes(store.get(bucket, f"{e}/part-0.parquet"))
        out[e] = str(p)
    return out


def build(store: Store, meta: dict | None = None, mode: str = "auto") -> dict:
    """Build gold from silver. mode: auto (httpfs, mirror on failure) | httpfs | mirror."""
    final = warehouse_path()
    final.parent.mkdir(parents=True, exist_ok=True)
    tmp_db = final.with_suffix(".building")
    tmp_db.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory() as tmp, duckdb.connect(str(tmp_db)) as con:
        read = "httpfs"
        try:
            if mode == "mirror":
                raise RuntimeError("mirror requested")
            sources = _httpfs_sources(con)
            con.execute(
                f"select 1 from read_parquet({_sql_str(sources['schools'])}) limit 0"
            ).fetchall()
        except Exception as e:  # no extension and no internet, or MinIO refused httpfs
            if mode == "httpfs":
                raise
            log.warning("httpfs unavailable, mirroring silver locally", extra={"err": repr(e)})
            read, sources = "mirror", _mirror_sources(store, Path(tmp))
        for e, src in sources.items():
            con.execute(f"create temp table s_{e} as select * from read_parquet({_sql_str(src)})")
        con.execute(GOLD_SQL)
        counts = {t: con.execute(f"select count(*) from {t}").fetchall()[0][0] for t in TABLES}
        info = {**(meta or {}), "silver_read": read, "gold_rows": counts}
        con.execute("create table gold_meta (key text, value text)")
        con.executemany(
            "insert into gold_meta values (?, ?)",
            [(k, json.dumps(v, default=str)) for k, v in sorted(info.items())],
        )
        con.execute("create table topic_linkage as select * from s_topic_linkage order by step")
        gold_dir = final.parent / "gold"
        gold_dir.mkdir(exist_ok=True)
        for t in TABLES:
            con.execute(f"copy {t} to {_sql_str(str(gold_dir / f'{t}.parquet'))} (format parquet)")
    os.replace(tmp_db, final)
    return info


def connect() -> duckdb.DuckDBPyConnection | None:
    """A read-only connection to the live warehouse, or None when it hasn't been built."""
    p = warehouse_path()
    return duckdb.connect(str(p), read_only=True) if p.exists() else None
