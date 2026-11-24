"""App database (MAIN_PROMPT §5.1). UUID keys, created_at/updated_at everywhere,
is_synthetic on every member-generated table, HNSW (cosine) on every embedding."""

import uuid
from datetime import date, datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from delve.db.session import Base

EMBED_DIM = 384  # all-MiniLM-L6-v2

ROLES = ("student", "faculty", "researcher", "admin")
TOPIC_SOURCES = ("onboarding", "declared", "inferred")
PAPER_KINDS = ("paper", "article", "link")
SOURCES = ("openalex", "arxiv", "semantic_scholar", "rss", "user")
POST_TYPES = ("discussion", "question", "paper_share")
VOTE_TARGETS = ("post", "comment")
EVENT_TYPES = (
    "view_paper", "view_post", "view_profile", "save", "unsave", "search", "search_click",
    "post_create", "comment_create", "upvote", "follow", "ask",
)  # fmt: skip


def pg_enum(name: str, values: tuple[str, ...]) -> Enum:
    return Enum(*values, name=name)


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )


def fk(target: str, *, nullable: bool = False, pk: bool = False, ondelete: str = "CASCADE") -> Any:
    return mapped_column(
        UUID(as_uuid=True),
        ForeignKey(target, ondelete=ondelete),
        nullable=nullable,
        primary_key=pk,
        index=not pk,
    )


def hnsw(table: str, column: str) -> Index:
    return Index(
        f"ix_{table}_{column}_hnsw",
        column,
        postgresql_using="hnsw",
        postgresql_ops={column: "vector_cosine_ops"},
    )


class Timestamps:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Synthetic:
    is_synthetic: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))


# ---------- people and graph ----------


class School(Timestamps, Base):
    __tablename__ = "schools"
    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(Text, unique=True)
    slug: Mapped[str] = mapped_column(Text, unique=True)


class User(Timestamps, Synthetic, Base):
    __tablename__ = "users"
    __table_args__ = (hnsw("users", "interest_embedding"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    email: Mapped[str] = mapped_column(Text, unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    handle: Mapped[str] = mapped_column(Text, unique=True)
    role: Mapped[str] = mapped_column(pg_enum("user_role", ROLES))
    school_id: Mapped[uuid.UUID | None] = fk("schools.id", nullable=True, ondelete="SET NULL")
    bio: Mapped[str | None] = mapped_column(Text)
    interests_text: Mapped[str | None] = mapped_column(Text)
    links: Mapped[list | None] = mapped_column(JSONB)
    avatar_url: Mapped[str | None] = mapped_column(Text)
    interest_embedding: Mapped[Any | None] = mapped_column(Vector(EMBED_DIM))
    pagerank: Mapped[float | None] = mapped_column(Float)
    community_id: Mapped[int | None] = mapped_column(Integer)
    onboarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Topic(Timestamps, Base):
    __tablename__ = "topics"
    __table_args__ = (hnsw("topics", "embedding"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    slug: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text)
    school_id: Mapped[uuid.UUID | None] = fk("schools.id", nullable=True, ondelete="SET NULL")
    parent_id: Mapped[uuid.UUID | None] = fk("topics.id", nullable=True, ondelete="SET NULL")
    embedding: Mapped[Any | None] = mapped_column(Vector(EMBED_DIM))


class UserTopic(Timestamps, Synthetic, Base):
    __tablename__ = "user_topics"
    user_id: Mapped[uuid.UUID] = fk("users.id", pk=True)
    topic_id: Mapped[uuid.UUID] = fk("topics.id", pk=True)
    source: Mapped[str] = mapped_column(pg_enum("topic_source", TOPIC_SOURCES), primary_key=True)
    weight: Mapped[float] = mapped_column(Float, server_default=text("1.0"))


class FollowUser(Timestamps, Synthetic, Base):
    __tablename__ = "follows_user"
    follower_id: Mapped[uuid.UUID] = fk("users.id", pk=True)
    followee_id: Mapped[uuid.UUID] = fk("users.id", pk=True)
    __table_args__ = (Index("ix_follows_user_followee", "followee_id"),)


class FollowTopic(Timestamps, Synthetic, Base):
    __tablename__ = "follows_topic"
    user_id: Mapped[uuid.UUID] = fk("users.id", pk=True)
    topic_id: Mapped[uuid.UUID] = fk("topics.id", pk=True)
    __table_args__ = (Index("ix_follows_topic_topic", "topic_id"),)


# ---------- papers and the library ----------


class Paper(Timestamps, Synthetic, Base):
    """The canonical record. Duplicates keep their row with canonical=false and merged_into set."""

    __tablename__ = "papers"
    __table_args__ = (hnsw("papers", "embedding"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[str] = mapped_column(pg_enum("paper_kind", PAPER_KINDS), server_default="paper")
    title: Mapped[str] = mapped_column(Text)
    abstract: Mapped[str | None] = mapped_column(Text)
    year: Mapped[int | None] = mapped_column(Integer, index=True)
    venue: Mapped[str | None] = mapped_column(Text)
    doi: Mapped[str | None] = mapped_column(Text, index=True)
    arxiv_id: Mapped[str | None] = mapped_column(Text, index=True)
    openalex_id: Mapped[str | None] = mapped_column(Text, index=True)
    s2_id: Mapped[str | None] = mapped_column(Text, index=True)
    url: Mapped[str | None] = mapped_column(Text)
    pdf_url: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(Text)
    cited_by_count: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    pagerank: Mapped[float | None] = mapped_column(Float)
    embedding: Mapped[Any | None] = mapped_column(Vector(EMBED_DIM))
    save_count: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    canonical: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    merged_into: Mapped[uuid.UUID | None] = fk("papers.id", nullable=True, ondelete="SET NULL")


class PaperSource(Timestamps, Synthetic, Base):
    __tablename__ = "paper_sources"
    __table_args__ = (UniqueConstraint("source", "source_id"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    paper_id: Mapped[uuid.UUID] = fk("papers.id")
    source: Mapped[str] = mapped_column(pg_enum("source_name", SOURCES))
    source_id: Mapped[str] = mapped_column(Text)
    bronze_key: Mapped[str | None] = mapped_column(Text)
    content_hash: Mapped[str | None] = mapped_column(Text)
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Author(Timestamps, Base):
    __tablename__ = "authors"
    id: Mapped[uuid.UUID] = uuid_pk()
    canonical_name: Mapped[str] = mapped_column(Text, index=True)
    orcid: Mapped[str | None] = mapped_column(Text, index=True)
    openalex_id: Mapped[str | None] = mapped_column(Text, index=True)
    s2_id: Mapped[str | None] = mapped_column(Text, index=True)


class AuthorAlias(Timestamps, Base):
    __tablename__ = "author_aliases"
    id: Mapped[uuid.UUID] = uuid_pk()
    author_id: Mapped[uuid.UUID] = fk("authors.id")
    raw_name: Mapped[str] = mapped_column(Text)
    normalised: Mapped[str] = mapped_column(Text, index=True)
    source: Mapped[str | None] = mapped_column(pg_enum("source_name", SOURCES))


class PaperAuthor(Timestamps, Base):
    __tablename__ = "paper_authors"
    paper_id: Mapped[uuid.UUID] = fk("papers.id", pk=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    author_id: Mapped[uuid.UUID] = fk("authors.id")
    raw_name: Mapped[str] = mapped_column(Text)


class MemberAuthorLink(Timestamps, Synthetic, Base):
    __tablename__ = "member_author_links"
    user_id: Mapped[uuid.UUID] = fk("users.id", pk=True)
    author_id: Mapped[uuid.UUID] = fk("authors.id", pk=True)
    confidence: Mapped[float] = mapped_column(Float, server_default=text("1.0"))
    __table_args__ = (Index("ix_member_author_links_author", "author_id"),)


class Citation(Timestamps, Base):
    __tablename__ = "citations"
    citing_id: Mapped[uuid.UUID] = fk("papers.id", pk=True)
    cited_id: Mapped[uuid.UUID] = fk("papers.id", pk=True)
    __table_args__ = (Index("ix_citations_cited", "cited_id"),)


class PaperTopic(Timestamps, Base):
    __tablename__ = "paper_topics"
    paper_id: Mapped[uuid.UUID] = fk("papers.id", pk=True)
    topic_id: Mapped[uuid.UUID] = fk("topics.id", pk=True)
    score: Mapped[float] = mapped_column(Float, server_default=text("1.0"))
    __table_args__ = (Index("ix_paper_topics_topic", "topic_id"),)


class Collection(Timestamps, Synthetic, Base):
    __tablename__ = "collections"
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = fk("users.id")
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    is_private: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class Save(Timestamps, Synthetic, Base):
    """note is private: never exposed to other users, search or the LLM."""

    __tablename__ = "saves"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "paper_id", "collection_id", postgresql_nulls_not_distinct=True
        ),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = fk("users.id")
    paper_id: Mapped[uuid.UUID] = fk("papers.id")
    collection_id: Mapped[uuid.UUID | None] = fk("collections.id", nullable=True)
    note: Mapped[str | None] = mapped_column(Text)


# ---------- social ----------


class Post(Timestamps, Synthetic, Base):
    __tablename__ = "posts"
    __table_args__ = (hnsw("posts", "embedding"), Index("ix_posts_created_at", "created_at"))
    id: Mapped[uuid.UUID] = uuid_pk()
    author_id: Mapped[uuid.UUID] = fk("users.id")
    type: Mapped[str] = mapped_column(pg_enum("post_type", POST_TYPES))
    title: Mapped[str | None] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    is_resolved: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    resolved_comment_id: Mapped[uuid.UUID | None] = fk(
        "comments.id", nullable=True, ondelete="SET NULL"
    )
    embedding: Mapped[Any | None] = mapped_column(Vector(EMBED_DIM))
    score_cache: Mapped[float | None] = mapped_column(Float)
    comment_count: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    upvote_count: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    is_hidden: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))


class PostTopic(Timestamps, Base):
    __tablename__ = "post_topics"
    post_id: Mapped[uuid.UUID] = fk("posts.id", pk=True)
    topic_id: Mapped[uuid.UUID] = fk("topics.id", pk=True)
    __table_args__ = (Index("ix_post_topics_topic", "topic_id"),)


class PostAttachment(Timestamps, Base):
    __tablename__ = "post_attachments"
    id: Mapped[uuid.UUID] = uuid_pk()
    post_id: Mapped[uuid.UUID] = fk("posts.id")
    paper_id: Mapped[uuid.UUID | None] = fk("papers.id", nullable=True)
    url: Mapped[str | None] = mapped_column(Text)


class Comment(Timestamps, Synthetic, Base):
    __tablename__ = "comments"
    __table_args__ = (hnsw("comments", "embedding"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    post_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("posts.id", ondelete="CASCADE", use_alter=True), index=True
    )
    parent_id: Mapped[uuid.UUID | None] = fk("comments.id", nullable=True)
    author_id: Mapped[uuid.UUID] = fk("users.id")
    body: Mapped[str] = mapped_column(Text)
    embedding: Mapped[Any | None] = mapped_column(Vector(EMBED_DIM))
    upvote_count: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    is_hidden: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))


class Vote(Timestamps, Synthetic, Base):
    __tablename__ = "votes"
    user_id: Mapped[uuid.UUID] = fk("users.id", pk=True)
    target_type: Mapped[str] = mapped_column(pg_enum("vote_target", VOTE_TARGETS), primary_key=True)
    target_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    value: Mapped[int] = mapped_column(SmallInteger, server_default=text("1"))
    __table_args__ = (Index("ix_votes_target", "target_type", "target_id"),)


class Notification(Timestamps, Synthetic, Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_created", "user_id", "created_at"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = fk("users.id")
    type: Mapped[str] = mapped_column(Text)
    actor_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    entity_type: Mapped[str | None] = mapped_column(Text)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# ---------- activity log ----------


class Event(Synthetic, Base):
    """The event stream behind recs, trends, spam and the warehouse. Real and synthetic share it."""

    __tablename__ = "events"
    __table_args__ = (
        Index("ix_events_ts", "ts"),
        Index("ix_events_user_ts", "user_id", "ts"),
        Index("ix_events_type_ts", "type", "ts"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    session_id: Mapped[str | None] = mapped_column(Text)
    type: Mapped[str] = mapped_column(pg_enum("event_type", EVENT_TYPES))
    entity_type: Mapped[str | None] = mapped_column(Text)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    query: Mapped[str | None] = mapped_column(Text)
    meta: Mapped[dict | None] = mapped_column(JSONB)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------- intelligence outputs ----------


class RagChunk(Timestamps, Base):
    __tablename__ = "rag_chunks"
    __table_args__ = (hnsw("rag_chunks", "embedding"), UniqueConstraint("paper_id", "chunk_ix"))
    id: Mapped[uuid.UUID] = uuid_pk()
    paper_id: Mapped[uuid.UUID] = fk("papers.id")
    chunk_ix: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[Any | None] = mapped_column(Vector(EMBED_DIM))


class RagLog(Timestamps, Base):
    __tablename__ = "rag_logs"
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    question: Mapped[str] = mapped_column(Text)
    retrieved: Mapped[list | None] = mapped_column(JSONB)
    answer: Mapped[str | None] = mapped_column(Text)
    citations: Mapped[list | None] = mapped_column(JSONB)
    provider: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(Text)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    abstained: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    cached: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    ts: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class LlmCache(Timestamps, Base):
    __tablename__ = "llm_cache"
    key_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    provider: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(Text)
    response: Mapped[str] = mapped_column(Text)


class TopicDaily(Timestamps, Base):
    """Daily topic activity (IST days), rebuilt by the trends job; trending and charts read it."""

    __tablename__ = "topic_daily"
    topic_id: Mapped[uuid.UUID] = fk("topics.id", pk=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    posts: Mapped[int] = mapped_column(Integer, server_default="0")
    saves: Mapped[int] = mapped_column(Integer, server_default="0")
    searches: Mapped[int] = mapped_column(Integer, server_default="0")
    views: Mapped[int] = mapped_column(Integer, server_default="0")
    total: Mapped[int] = mapped_column(Integer, server_default="0")
    members: Mapped[int] = mapped_column(Integer, server_default="0")  # distinct; what alerts use


class TrendAlert(Timestamps, Base):
    __tablename__ = "trend_alerts"
    __table_args__ = (UniqueConstraint("topic_id", "day", "method"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    topic_id: Mapped[uuid.UUID] = fk("topics.id")
    day: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    count: Mapped[float] = mapped_column(Float)
    baseline_mean: Mapped[float | None] = mapped_column(Float)
    baseline_std: Mapped[float | None] = mapped_column(Float)
    z: Mapped[float | None] = mapped_column(Float)
    method: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        pg_enum("alert_status", ("open", "acknowledged", "dismissed")), server_default="open"
    )


class Flag(Timestamps, Base):
    __tablename__ = "flags"
    __table_args__ = (
        Index("ix_flags_entity", "entity_type", "entity_id"),
        UniqueConstraint("entity_type", "entity_id", "model"),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    entity_type: Mapped[str] = mapped_column(pg_enum("flag_entity", ("user", "post", "comment")))
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    score: Mapped[float] = mapped_column(Float)
    reasons: Mapped[list | None] = mapped_column(JSONB)
    model: Mapped[str] = mapped_column(pg_enum("flag_model", ("iforest", "rules")))
    status: Mapped[str] = mapped_column(
        pg_enum("flag_status", ("open", "confirmed", "dismissed")), server_default="open"
    )
    reviewed_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RecsCache(Timestamps, Base):
    __tablename__ = "recs_cache"
    user_id: Mapped[uuid.UUID] = fk("users.id", pk=True)
    kind: Mapped[str] = mapped_column(
        pg_enum("recs_kind", ("papers", "people", "posts")), primary_key=True
    )
    items: Mapped[list] = mapped_column(JSONB)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class PaperAlsoSaved(Timestamps, Base):
    __tablename__ = "paper_also_saved"
    paper_id: Mapped[uuid.UUID] = fk("papers.id", pk=True)
    items: Mapped[list] = mapped_column(JSONB)
    method: Mapped[str] = mapped_column(Text)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


# ---------- pipeline bookkeeping ----------


class IngestState(Timestamps, Base):
    __tablename__ = "ingest_state"
    source: Mapped[str] = mapped_column(Text, primary_key=True)
    watermark: Mapped[str | None] = mapped_column(Text)
    cursor: Mapped[str | None] = mapped_column(Text)


class IngestRun(Timestamps, Base):
    __tablename__ = "ingest_runs"
    id: Mapped[uuid.UUID] = uuid_pk()
    source: Mapped[str] = mapped_column(Text, index=True)
    mode: Mapped[str] = mapped_column(pg_enum("ingest_mode", ("full", "incremental")))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fetched: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    new: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    updated: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    unchanged: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    failed: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    status: Mapped[str] = mapped_column(Text, server_default="running")
    error: Mapped[str | None] = mapped_column(Text)


class IngestManifest(Timestamps, Base):
    __tablename__ = "ingest_manifest"
    bronze_key: Mapped[str] = mapped_column(Text, primary_key=True)
    source: Mapped[str] = mapped_column(Text)
    run_id: Mapped[uuid.UUID | None] = fk("ingest_runs.id", nullable=True, ondelete="SET NULL")
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    content_hash: Mapped[str | None] = mapped_column(Text)
