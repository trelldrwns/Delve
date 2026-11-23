"""The synthetic university (MAIN_PROMPT §6.2): members, follows and six months of activity.

Everything is simulated in memory from one seeded `random.Random`, in time order, then
bulk-inserted into the same tables the app writes, with is_synthetic = true. Activity is a
stream of sessions (search -> click -> view -> save, browse posts -> upvote/comment, post),
with weekday seasonality, an exam lull, planted topic spikes and four spam behaviours.
"""

import bisect
import math
import random
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from delve.db.models import School, Topic, User
from delve.synth import text as tx

IST = timezone(timedelta(hours=5, minutes=30))
START, END = date(2026, 5, 16), date(2026, 11, 15)  # 184 days, inclusive
LULL = (date(2026, 9, 21), date(2026, 10, 4))  # mid-semester exams
LULL_FACTOR = 0.45
SPIKE_FLOOR = 0.05  # spike volume floor: share of daily sessions (a popular topic's level)
WEEKDAY = (1.0, 1.05, 1.05, 1.0, 0.9, 0.55, 0.45)  # Mon..Sun
HOURS = (0.2, 0.1, 0.05, 0.02, 0.02, 0.05, 0.2, 0.5, 0.9, 1.2, 1.4, 1.4,
         1.2, 1.0, 1.1, 1.2, 1.2, 1.1, 1.0, 1.1, 1.3, 1.4, 1.1, 0.6)  # fmt: skip
DOMAIN = "delve.example.org"
ROLE_ACTIVITY = {"student": 1.0, "faculty": 0.8, "researcher": 1.1}
POST_RATE = {"student": 0.10, "faculty": 0.14, "researcher": 0.16}
SPAM_BEHAVIOURS = (
    ("link_spam",) * 2 + ("duplicate_crosspost",) * 2 + ("vote_ring",) * 3 + ("burst",)
)


@dataclass(frozen=True)
class Spike:
    topic: str  # slug
    start: date
    days: int
    magnitude: float  # peak multiplier on the topic's activity
    shape: str = "step"  # step | ramp (linear up to the magnitude)

    def factor(self, d: date) -> float:
        i = (d - self.start).days
        if not 0 <= i < self.days:
            return 1.0
        if self.shape == "ramp":
            return 1.0 + (self.magnitude - 1.0) * (i + 1) / self.days
        return self.magnitude


SPIKES = (
    Spike("fintech", date(2026, 7, 12), 2, 8.0),  # Sunday
    Spike("ai-governance", date(2026, 8, 11), 5, 5.0),  # Tuesday
    Spike("quantum-computing", date(2026, 9, 5), 3, 6.0),  # Saturday
    Spike("genomics", date(2026, 10, 14), 4, 4.0),  # Wednesday
    Spike("climate-policy", date(2026, 10, 26), 14, 5.0, "ramp"),  # gradual
)


@dataclass
class Scale:
    per_school: dict[str, int] = field(
        default_factory=lambda: {
            "engineering": 30,
            "management": 18,
            "law": 16,
            "biosciences": 18,
            "natural-sciences": 18,
            "arts": 18,
        }
    )
    sessions_per_day: float = 45.0
    start: date = START
    end: date = END
    spikes: tuple[Spike, ...] = SPIKES
    duplicates: int = 80
    variants: int = 100
    homonyms: int = 15


# ---------- world (read from the corpus) ----------


@dataclass
class PaperRef:
    id: uuid.UUID
    title: str
    abstract: str | None
    year: int | None
    topics: list[str]


@dataclass
class World:
    schools: dict[str, uuid.UUID]
    topics: dict[str, tuple[uuid.UUID, str, str]]  # slug -> (id, name, school slug)
    school_topics: dict[str, list[str]]
    papers: dict[str, list[PaperRef]]  # topic slug -> papers, most cited first
    bank: dict[str, list[str]]
    authors: dict[str, list[uuid.UUID]]  # topic slug -> corpus authors (OpenAlex IDs)
    taken_handles: set[str]
    taken_emails: set[str]


def load_world(db: Session) -> World:
    schools = dict(db.execute(select(School.slug, School.id).order_by(School.slug)).all())
    slug_of = {v: k for k, v in schools.items()}
    topics = {
        slug: (tid, name, slug_of.get(sid))
        for slug, tid, name, sid in db.execute(
            select(Topic.slug, Topic.id, Topic.name, Topic.school_id).order_by(Topic.slug)
        )
    }
    school_topics: dict[str, list[str]] = {s: [] for s in schools}
    for slug, (_, _, s) in topics.items():
        if s:
            school_topics[s].append(slug)
    rows = db.execute(
        text(
            "select p.id, p.title, p.abstract, p.year, p.cited_by_count, t.slug, "
            "min(ps.source || ':' || ps.source_id) as key "
            "from papers p join paper_topics pt on pt.paper_id = p.id "
            "join topics t on t.id = pt.topic_id "
            "join paper_sources ps on ps.paper_id = p.id and not ps.is_synthetic "
            "where p.canonical and not p.is_synthetic "
            "group by p.id, t.slug order by key, t.slug"
        )
    ).all()
    refs: dict[uuid.UUID, PaperRef] = {}
    ranked: dict[str, list[tuple]] = {}
    for pid, title, abstract, year, cites, slug, key in rows:
        ref = refs.setdefault(pid, PaperRef(pid, title, abstract, year, []))
        ref.topics.append(slug)
        ranked.setdefault(slug, []).append((-(cites or 0), key, ref))
    papers = {t: [r for *_, r in sorted(v, key=lambda x: x[:2])] for t, v in ranked.items()}
    bank = tx.keyword_bank({t: [p.title for p in ps] for t, ps in papers.items()})
    authors: dict[str, list[uuid.UUID]] = {}
    for slug, aid in _authors_by_topic(db):
        authors.setdefault(slug, []).append(aid)
    users = db.execute(select(User.handle, User.email).where(~User.is_synthetic)).all()
    return World(
        schools,
        topics,
        school_topics,
        papers,
        bank,
        authors,
        {h for h, _ in users},
        {e.lower() for _, e in users},
    )


def _authors_by_topic(db: Session) -> list[tuple[str, uuid.UUID]]:
    """First three authors of each paper, per topic, ordered by their OpenAlex ID."""
    rows = db.execute(
        text(
            "select distinct t.slug, a.id, a.openalex_id from paper_authors pa "
            "join authors a on a.id = pa.author_id and a.openalex_id is not null "
            "join paper_topics pt on pt.paper_id = pa.paper_id "
            "join topics t on t.id = pt.topic_id "
            "join papers p on p.id = pa.paper_id and not p.is_synthetic "
            "where pa.position < 3 order by t.slug, a.openalex_id"
        )
    ).all()
    return [(slug, aid) for slug, aid, _ in rows]


# ---------- simulation state ----------


@dataclass
class Member:
    id: uuid.UUID
    name: str
    handle: str
    email: str
    role: str
    school: str | None
    topics: list[str]
    joined: datetime
    activity: float
    spam: str | None = None
    spam_start: datetime | None = None
    following: set = field(default_factory=set)
    saved: set = field(default_factory=set)
    voted: set = field(default_factory=set)
    collections: list = field(default_factory=list)


@dataclass
class PostS:
    id: uuid.UUID
    author: Member
    type: str
    topics: list[str]
    ts: datetime
    upvotes: int = 0
    comments: list = field(default_factory=list)  # (id, author, ts, is_answer)


@dataclass
class Uni:
    rows: dict[str, list[dict]]
    members: list[Member]
    spam: list[dict]
    demo: dict[str, str]


class Sim:
    def __init__(self, world: World, rng: random.Random, scale: Scale, password_hash: str):
        self.w, self.rng, self.scale, self.pw = world, rng, scale, password_hash
        self.rows: dict[str, list[dict]] = {
            k: []
            for k in (
                "users", "user_topics", "follows_topic", "follows_user", "member_author_links",
                "collections", "posts", "comments", "post_topics", "post_attachments", "votes",
                "saves", "events", "notifications",
            )
        }  # fmt: skip
        self.posts: list[PostS] = []
        self.post_ts: list[datetime] = []
        self.handles = set(world.taken_handles)
        self.names: set[str] = set()
        self.end_dt = datetime.combine(scale.end, time(23, 59), IST)
        self.live_topics = sorted(t for t, ps in world.papers.items() if ps)

    # ----- helpers -----

    def uid(self) -> uuid.UUID:
        return uuid.UUID(int=self.rng.getrandbits(128), version=4)

    def at(self, d: date) -> datetime:
        h = self.rng.choices(range(24), HOURS)[0]
        return datetime.combine(d, time(h, self.rng.randrange(60), self.rng.randrange(60)), IST)

    def poisson(self, lam: float) -> int:
        if lam <= 0:
            return 0
        if lam > 60:  # normal approximation; Knuth's loop underflows for large lambda
            return max(0, round(self.rng.gauss(lam, math.sqrt(lam))))
        k, p, limit = 0, 1.0, math.exp(-lam)
        while (p := p * self.rng.random()) > limit:
            k += 1
        return k

    def event(self, m: Member | None, kind: str, ts: datetime, sid: str | None = None,
              entity: tuple[str, uuid.UUID] | None = None, query: str | None = None,
              meta: dict | None = None) -> None:  # fmt: skip
        self.rows["events"].append(
            {
                "user_id": m.id if m else None,
                "session_id": sid,
                "type": kind,
                "entity_type": entity[0] if entity else None,
                "entity_id": entity[1] if entity else None,
                "query": query,
                "meta": meta,
                "ts": ts,
                "is_synthetic": True,
            }
        )

    def notify(self, to: Member, kind: str, actor: Member, entity: tuple[str, uuid.UUID],
               ts: datetime) -> None:  # fmt: skip
        if to is actor:
            return
        read = ts + timedelta(hours=self.rng.randint(2, 72))
        self.rows["notifications"].append(
            {
                "id": self.uid(),
                "user_id": to.id,
                "type": kind,
                "actor_id": actor.id,
                "entity_type": entity[0],
                "entity_id": entity[1],
                "read_at": read if read < self.end_dt and self.rng.random() < 0.8 else None,
                "created_at": ts,
                "updated_at": ts,
                "is_synthetic": True,
            }
        )

    def ctx(self, topic: str, paper: PaperRef | None = None) -> dict:
        c = {"topic": self.w.topics[topic][1], "kws": self.w.bank.get(topic) or [topic]}
        if paper:
            c.update(title=paper.title, snip=tx.snippet(paper.abstract), year=paper.year)
        other = self.pick_paper(topic)
        c["other"] = other.title if other else ""
        fac = [m for m in self.members if m.role == "faculty"]
        c["faculty"] = self.rng.choice(fac).name.split()[-1] if fac else "Rao"
        return c

    def pick_paper(self, topic: str) -> PaperRef | None:
        """Zipf-like popularity inside the topic (most cited first)."""
        ps = self.w.papers.get(topic)
        if not ps:
            return None
        weights = self._zipf(len(ps))
        return self.rng.choices(ps, cum_weights=weights)[0]

    _zipf_cache: dict[int, list[float]] = {}

    def _zipf(self, n: int) -> list[float]:
        if n not in self._zipf_cache:
            acc, out = 0.0, []
            for r in range(n):
                acc += 1 / (r + 1) ** 1.1
                out.append(acc)
            self._zipf_cache[n] = out
        return self._zipf_cache[n]

    def topic_of(self, m: Member) -> str:
        own = [t for t in m.topics if t in self.w.papers]
        if own and self.rng.random() < 0.9:
            return self.rng.choice(own)
        return self.rng.choice(self.live_topics)

    # ----- members -----

    def new_name(self) -> tuple[str, str]:
        while True:
            name = f"{self.rng.choice(tx.FIRST)} {self.rng.choice(tx.LAST)}"
            if name in self.names:
                continue
            handle = re.sub(r"[^a-z0-9]", "", name.lower())[:20]
            n = 2
            while handle in self.handles:
                handle = f"{handle[:18]}{n}"
                n += 1
            self.names.add(name)
            self.handles.add(handle)
            return name, handle

    def member(self, role: str, school: str | None, joined: datetime, topics: list[str],
               email: str | None = None) -> Member:  # fmt: skip
        name, handle = self.new_name()
        act = self.rng.lognormvariate(0, 0.8) * ROLE_ACTIVITY.get(role, 0)
        return Member(
            self.uid(), name, handle, email or f"{handle}@{DOMAIN}", role, school, topics,
            joined, act,
        )  # fmt: skip

    def join_date(self, role: str) -> datetime:
        s = self.scale
        span = (s.end - s.start).days
        if role in ("faculty", "researcher", "admin"):
            off = self.rng.randint(0, 9)
        else:
            r = self.rng.random()
            sem = (date(2026, 8, 1) - s.start).days
            if r < 0.55 or not 0 <= sem < span - 20:
                off = self.rng.randint(0, 13)
            elif r < 0.85:
                off = sem + self.rng.randint(0, 19)
            else:
                off = self.rng.randint(0, span - 14)
        return self.at(s.start + timedelta(days=min(off, span)))

    def interests(self, school: str) -> list[str]:
        own = self.w.school_topics[school]
        picks = self.rng.sample(own, min(len(own), self.rng.randint(2, 4)))
        if self.rng.random() < 0.15:
            other = [t for s, ts in self.w.school_topics.items() if s != school for t in ts]
            picks.append(self.rng.choice(other))
        return picks

    def make_members(self) -> None:
        self.members: list[Member] = []
        for school, n in self.scale.per_school.items():
            n_fac, n_res = round(n * 0.21), round(n * 0.11)
            roles = ["faculty"] * n_fac + ["researcher"] * n_res + ["student"] * (n - n_fac - n_res)
            self.rng.shuffle(roles)
            for role in roles:
                self.members.append(
                    self.member(role, school, self.join_date(role), self.interests(school))
                )
        # demo personas (README): rich histories so every screen has data
        fac = next(m for m in self.members if m.role == "faculty")
        stu = next(m for m in self.members if m.role == "student")
        fac.email, fac.activity = f"faculty@{DOMAIN}", max(fac.activity, 1.5) * 2
        stu.email, stu.activity = f"student@{DOMAIN}", max(stu.activity, 1.5) * 3
        stu.joined = self.at(self.scale.start)
        self.demo = {"faculty": fac.email, "student": stu.email}
        # spam accounts: normal-looking students who turn abusive later
        pool = [m for m in self.members if m.role == "student" and m is not stu]
        for m, behaviour in zip(self.rng.sample(pool, len(SPAM_BEHAVIOURS)), SPAM_BEHAVIOURS,
                                strict=True):  # fmt: skip
            m.spam, m.activity = behaviour, 0.3
            span = (self.scale.end - self.scale.start).days  # join 30-62% into the window
            off = self.rng.randint(round(span * 0.3), round(span * 0.62))
            m.joined = self.at(self.scale.start + timedelta(days=off))
        ring = [m for m in self.members if m.spam == "vote_ring"]
        for m in self.members:
            if m.spam:
                lead = max(r.joined for r in ring) if m.spam == "vote_ring" else m.joined
                m.spam_start = lead + timedelta(days=self.rng.randint(7, 20))
        self.admins = [
            self.member("admin", None, self.at(self.scale.start), [], f"admin@{DOMAIN}"),
            self.member("admin", None, self.at(self.scale.start), [], f"admin2@{DOMAIN}"),
        ]
        newbie = self.member("student", None, self.end_dt - timedelta(hours=2), [],
                             f"newstudent@{DOMAIN}")  # fmt: skip
        newbie.activity = 0.0
        self.newbie = newbie
        self.demo |= {"admin": self.admins[0].email, "new_student": newbie.email}

        for m in [*self.members, *self.admins, newbie]:
            self.rows["users"].append(self.user_row(m))
            for t in m.topics:
                tid = self.w.topics[t][0]
                self.rows["user_topics"].append(
                    {"user_id": m.id, "topic_id": tid, "source": "onboarding", "weight": 1.0,
                     "created_at": m.joined, "updated_at": m.joined, "is_synthetic": True}
                )  # fmt: skip
            follows = list(m.topics)
            if m.school and self.rng.random() < 0.3:
                extra = [t for t in self.w.school_topics[m.school] if t not in follows]
                follows += self.rng.sample(extra, min(1, len(extra)))
            for t in follows:
                ts = m.joined + timedelta(minutes=self.rng.randint(1, 30))
                self.rows["follows_topic"].append(
                    {"user_id": m.id, "topic_id": self.w.topics[t][0], "created_at": ts,
                     "updated_at": ts, "is_synthetic": True}
                )  # fmt: skip
        self.author_links()

    def user_row(self, m: Member) -> dict:
        names = [self.w.topics[t][1] for t in m.topics]
        school = m.school
        if m.role == "student" and school:
            prog = self.rng.choice(tx.PROGRAMMES[school])
            bio = f"{self.rng.choice(tx.YEARS)} {prog} student. Into {', '.join(names[:2])}."
        elif m.role == "faculty":
            bio = f"Faculty, {self.rng.choice(('Assistant', 'Associate'))} Professor. Works on " \
                  f"{' and '.join(names[:2])}."  # fmt: skip
        elif m.role == "researcher":
            bio = f"Research fellow working on {names[0] if names else 'research methods'}."
        elif m.role == "admin":
            bio = "Delve administrator, university library."
        else:
            bio = None
        return {
            "id": m.id,
            "email": m.email,
            "password_hash": self.pw,
            "name": m.name,
            "handle": m.handle,
            "role": m.role,
            "school_id": self.w.schools.get(m.school) if m.school else None,
            "bio": bio,
            "interests_text": ", ".join(names) or None,
            "onboarded_at": m.joined if m.topics or m.role == "admin" else None,
            "created_at": m.joined,
            "updated_at": m.joined,
            "is_synthetic": True,
        }

    def author_links(self) -> None:
        used: set[uuid.UUID] = set()
        for m in self.members:
            if m.role not in ("faculty", "researcher"):
                continue
            pool = sorted({a for t in m.topics for a in self.w.authors.get(t, []) if a not in used})
            for aid in self.rng.sample(pool, min(len(pool), self.rng.randint(2, 6))):
                used.add(aid)
                self.rows["member_author_links"].append(
                    {"user_id": m.id, "author_id": aid,
                     "confidence": round(self.rng.uniform(0.7, 1.0), 2),
                     "created_at": m.joined, "updated_at": m.joined, "is_synthetic": True}
                )  # fmt: skip

    # ----- follows: preferential attachment, denser within schools -----

    def follow(self, a: Member, b: Member, ts: datetime, sid: str | None = None) -> None:
        if b.id in a.following or a is b or ts > self.end_dt:
            return
        a.following.add(b.id)
        self.rows["follows_user"].append(
            {"follower_id": a.id, "followee_id": b.id, "created_at": ts, "updated_at": ts,
             "is_synthetic": True}
        )  # fmt: skip
        self.event(a, "follow", ts, sid, ("user", b.id))
        self.notify(b, "follow", a, ("user", a.id), ts)

    def make_follows(self) -> None:
        indeg: dict[uuid.UUID, int] = {}
        order = sorted(self.members, key=lambda m: m.joined)
        for i, a in enumerate(order):
            others = [b for b in order if b is not a]
            weights = [
                (indeg.get(b.id, 0) + 1)
                * (4 if b.school == a.school else 1)
                * (2 if set(a.topics) & set(b.topics) else 1)
                * (1.5 if b.role == "faculty" else 1)
                * (1 if j < i else 0.3)  # mostly follow people already here
                for j, b in enumerate(others)
            ]
            for _ in range(self.rng.randint(3, 8)):
                b = self.rng.choices(others, weights)[0]
                ts = max(a.joined, b.joined) + timedelta(days=self.rng.expovariate(1 / 10))
                if b.id not in a.following:
                    indeg[b.id] = indeg.get(b.id, 0) + 1
                self.follow(a, b, ts)
        ring = [m for m in self.members if m.spam == "vote_ring"]
        for a in ring:
            for b in ring:
                self.follow(a, b, a.spam_start - timedelta(days=2))
        for a in (m for m in self.members if m.spam in ("link_spam", "duplicate_crosspost")):
            for b in self.rng.sample(self.members, min(30, len(self.members))):
                self.follow(a, b, a.spam_start + timedelta(hours=self.rng.randint(1, 240)))

    # ----- content -----

    def add_post(self, m: Member, topic: str, ts: datetime, sid: str | None,
                 kind: str | None = None, body: tuple[str, str] | None = None,
                 extra_topics: list[str] | None = None,
                 url: str | None = None) -> PostS:  # fmt: skip
        kind = kind or self.rng.choices(("discussion", "question", "paper_share"), (5, 3, 2))[0]
        paper = self.pick_paper(topic)
        if body is None:
            bank = {"discussion": tx.DISCUSSION, "question": tx.QUESTION, "paper_share": tx.SHARE}
            title_t, body_t = self.rng.choice(bank[kind])
            c = self.ctx(topic, paper)
            body = (tx.fill(title_t, self.rng, c), tx.fill(body_t, self.rng, c))
        topics = [topic]
        if extra_topics:
            topics += [t for t in extra_topics if t not in topics]
        elif self.rng.random() < 0.35:
            alt = [t for t in ((paper.topics if paper else []) + m.topics) if t != topic]
            if alt:
                topics.append(self.rng.choice(alt))
        p = PostS(self.uid(), m, kind, topics, ts)
        self.rows["posts"].append(
            {"id": p.id, "author_id": m.id, "type": kind, "title": body[0], "body": body[1],
             "created_at": ts, "updated_at": ts, "is_synthetic": True}
        )  # fmt: skip
        for t in topics:
            self.rows["post_topics"].append(
                {"post_id": p.id, "topic_id": self.w.topics[t][0], "created_at": ts,
                 "updated_at": ts}
            )  # fmt: skip
        attach = {"paper_share": 1.0, "discussion": 0.4, "question": 0.2}[kind]
        if url or (paper and self.rng.random() < attach):
            self.rows["post_attachments"].append(
                {"id": self.uid(), "post_id": p.id, "paper_id": None if url else paper.id,
                 "url": url, "created_at": ts, "updated_at": ts}
            )  # fmt: skip
        self.event(m, "post_create", ts, sid, ("post", p.id), meta={"type": kind})
        i = bisect.bisect(self.post_ts, ts)
        self.post_ts.insert(i, ts)
        self.posts.insert(i, p)
        return p

    def add_comment(self, m: Member, p: PostS, ts: datetime, sid: str | None,
                    body: str | None = None) -> None:  # fmt: skip
        answering = p.type == "question" and m is not p.author and self.rng.random() < 0.6
        if body is None:
            c = self.ctx(p.topics[0])
            body = tx.fill(self.rng.choice(tx.ANSWER if answering else tx.COMMENT), self.rng, c)
        parent = None
        earlier = [c for c in p.comments if c[2] < ts]  # the spam pass runs after the sessions
        if earlier and self.rng.random() < 0.3:
            parent = self.rng.choice(earlier)
        cid = self.uid()
        self.rows["comments"].append(
            {"id": cid, "post_id": p.id, "parent_id": parent[0] if parent else None,
             "author_id": m.id, "body": body, "created_at": ts, "updated_at": ts,
             "is_synthetic": True}
        )  # fmt: skip
        p.comments.append((cid, m, ts, answering))
        self.event(m, "comment_create", ts, sid, ("comment", cid), meta={"post_id": str(p.id)})
        self.notify(p.author, "reply", m, ("post", p.id), ts)
        if parent and parent[1] is not p.author:
            self.notify(parent[1], "reply", m, ("comment", cid), ts)

    def upvote(self, m: Member, target: str, tid: uuid.UUID, ts: datetime, sid: str | None) -> bool:
        if (target, tid) in m.voted:
            return False
        m.voted.add((target, tid))
        self.rows["votes"].append(
            {"user_id": m.id, "target_type": target, "target_id": tid, "value": 1,
             "created_at": ts, "updated_at": ts, "is_synthetic": True}
        )  # fmt: skip
        self.event(m, "upvote", ts, sid, (target, tid))
        return True

    def save(self, m: Member, paper: PaperRef, topic: str, ts: datetime, sid: str) -> None:
        if paper.id in m.saved:
            return
        m.saved.add(paper.id)
        self.event(m, "save", ts, sid, ("paper", paper.id))
        if self.rng.random() < 0.04:  # changed their mind later
            later = ts + timedelta(days=self.rng.randint(1, 20))
            if later < self.end_dt:
                self.event(m, "unsave", later, None, ("paper", paper.id))
                return
        coll = None
        if self.rng.random() < 0.35:
            if not m.collections or (len(m.collections) < 3 and self.rng.random() < 0.15):
                cid = self.uid()
                name = tx.fill(self.rng.choice(tx.COLLECTIONS), self.rng, self.ctx(topic))
                self.rows["collections"].append(
                    {"id": cid, "user_id": m.id, "name": name, "description": None,
                     "is_private": self.rng.random() < 0.8, "created_at": ts, "updated_at": ts,
                     "is_synthetic": True}
                )  # fmt: skip
                m.collections.append(cid)
            coll = self.rng.choice(m.collections)
        note = None
        if self.rng.random() < 0.15:
            note = tx.fill(self.rng.choice(tx.NOTES), self.rng, self.ctx(topic))
        self.rows["saves"].append(
            {"id": self.uid(), "user_id": m.id, "paper_id": paper.id, "collection_id": coll,
             "note": note, "created_at": ts, "updated_at": ts, "is_synthetic": True}
        )  # fmt: skip

    def query(self, topic: str) -> str:
        kws = self.w.bank.get(topic) or [topic]
        r = self.rng.random()
        if r < 0.3:
            return self.w.topics[topic][1].lower()
        if r < 0.55:
            return self.rng.choice(kws)
        if r < 0.8 and len(kws) > 1:
            return " ".join(self.rng.sample(kws, 2))
        p = self.pick_paper(topic)
        return " ".join(p.title.lower().split()[:4]) if p else kws[0]

    def recent_posts(self, ts: datetime, days: int = 14) -> list[PostS]:
        lo = bisect.bisect(self.post_ts, ts - timedelta(days=days))
        hi = bisect.bisect(self.post_ts, ts)
        return self.posts[lo:hi]

    # ----- sessions -----

    def session(self, m: Member, ts: datetime, forced: str | None) -> None:
        rng = self.rng
        sid = f"{rng.getrandbits(64):016x}"
        topic = forced or self.topic_of(m)
        if topic not in self.w.papers:
            topic = rng.choice(self.live_topics)

        def step() -> datetime:
            nonlocal ts
            ts += timedelta(seconds=rng.randint(20, 240))
            return ts

        viewed: list[PaperRef] = []
        r = rng.random()
        if r < 0.45:
            q = self.query(topic)
            self.event(m, "search", step(), sid, query=q, meta={"results": rng.randint(5, 40)})
            if rng.random() < 0.7 and (p := self.pick_paper(topic)):
                rank = rng.choices(range(1, 11), [1 / k for k in range(1, 11)])[0]
                self.event(m, "search_click", step(), sid, ("paper", p.id), q, {"rank": rank})
                self.event(m, "view_paper", step(), sid, ("paper", p.id), meta={"from": "search"})
                viewed.append(p)
        elif r < 0.75:
            for _ in range(rng.randint(1, 3)):
                if p := self.pick_paper(topic):
                    self.event(m, "view_paper", step(), sid, ("paper", p.id))
                    viewed.append(p)
        for p in viewed:
            if rng.random() < 0.4:
                self.save(m, p, topic, step(), sid)

        if rng.random() < 0.55 and (
            recent := [p for p in self.recent_posts(ts) if p.author is not m]
        ):
            weights = [
                (3 if topic in p.topics else 1)
                * (3 if p.author.id in m.following else 1)
                * math.sqrt(1 + p.upvotes)
                for p in recent
            ]
            for p in {id(p): p for p in rng.choices(recent, weights, k=rng.randint(1, 4))}.values():
                self.event(m, "view_post", step(), sid, ("post", p.id))
                if rng.random() < 0.3 and self.upvote(m, "post", p.id, step(), sid):
                    p.upvotes += 1
                if rng.random() < 0.25:
                    self.add_comment(m, p, step(), sid)
                for cid, author, cts, _ in p.comments[:5]:
                    if author is not m and cts < ts and rng.random() < 0.12:
                        self.upvote(m, "comment", cid, step(), sid)
                if rng.random() < 0.08:
                    self.event(m, "view_profile", step(), sid, ("user", p.author.id))
                    if rng.random() < 0.25:
                        self.follow(m, p.author, step(), sid)

        if rng.random() < POST_RATE[m.role] * (1.5 if forced else 1.0):
            self.add_post(m, topic, step(), sid)
        if rng.random() < 0.03:
            q = tx.fill(rng.choice(tx.ASK), rng, self.ctx(topic))
            self.event(m, "ask", step(), sid, query=q)

    def day_weight(self, d: date) -> float:
        w = WEEKDAY[d.weekday()]
        return w * LULL_FACTOR if LULL[0] <= d <= LULL[1] else w

    def run_sessions(self) -> None:
        normal = list(self.members)
        shares = self.topic_shares(normal)
        d = self.scale.start
        while d <= self.scale.end:
            day_end = datetime.combine(d, time(23, 59), IST)
            active = [m for m in normal if m.joined <= day_end and m.activity > 0]
            weights = [m.activity for m in active]
            if active:
                lam = self.scale.sessions_per_day * self.day_weight(d) * len(active) / len(normal)
                plan = [
                    (self.at(d), self.rng.choices(active, weights)[0], None)
                    for _ in range(self.poisson(lam))
                ]
                for sp in self.scale.spikes:
                    f = sp.factor(d)
                    if f <= 1.0 or sp.topic not in self.w.papers:
                        continue
                    share = max(shares[sp.topic], SPIKE_FLOOR)
                    lam_t = self.scale.sessions_per_day * self.day_weight(d) * share
                    tw = [m.activity * (3 if sp.topic in m.topics else 0.3) for m in active]
                    plan += [
                        (self.at(d), self.rng.choices(active, tw)[0], sp.topic)
                        for _ in range(self.poisson(lam_t * (f - 1.0)))
                    ]
                plan.sort(key=lambda x: x[0])
                for ts, m, forced in plan:
                    if ts >= m.joined:
                        self.session(m, ts, forced)
            d += timedelta(days=1)

    def topic_shares(self, members: list[Member]) -> dict[str, float]:
        """Expected share of sessions per topic (0.9 on own interests, 0.1 uniform)."""
        total = sum(m.activity for m in members) or 1.0
        shares = dict.fromkeys(self.w.topics, 0.0)
        for m in members:
            own = [t for t in m.topics if t in self.w.papers]
            for t in self.live_topics:
                shares[t] += m.activity * 0.1 / len(self.live_topics)
            for t in own:
                shares[t] += m.activity * 0.9 / len(own)
        return {t: v / total for t, v in shares.items()}

    # ----- spam behaviours -----

    def run_spam(self) -> list[dict]:
        rng, truth, last = self.rng, [], self.scale.end
        for m in (m for m in self.members if m.spam):
            truth.append(
                {"user_id": str(m.id), "handle": m.handle, "behaviour": m.spam,
                 "start_day": m.spam_start.date().isoformat()}
            )  # fmt: skip
        for m in (m for m in self.members if m.spam == "link_spam"):
            for day in range(40):
                d = m.spam_start.date() + timedelta(days=day)
                if d > last:
                    break
                url = rng.choice(tx.SPAM_URLS)
                if rng.random() < 0.6:
                    t = rng.choice(self.live_topics)
                    body = tx.fill(rng.choice(tx.SPAM_POSTS), rng, self.ctx(t) | {"url": url})
                    self.add_post(m, t, self.at(d), None, "discussion",
                                  (body.split(":")[0][:80], body), url=url)  # fmt: skip
                for _ in range(rng.randint(1, 3)):
                    ts = self.at(d)
                    if recent := self.recent_posts(ts):
                        self.add_comment(m, rng.choice(recent), ts, None, f"Check this out: {url}")
        for m in (m for m in self.members if m.spam == "duplicate_crosspost"):
            msg = rng.choice(tx.CROSSPOST)
            day = 0
            while day < 45 and m.spam_start.date() + timedelta(days=day) <= last:
                ts = self.at(m.spam_start.date() + timedelta(days=day))
                for t in rng.sample(self.live_topics, rng.randint(3, 4)):
                    body = msg + rng.choice(("", "!", " Please share.", " 🙏"))
                    self.add_post(m, t, ts, None, "discussion", ("Don't miss this", body), [])
                    ts += timedelta(minutes=rng.randint(1, 10))
                day += rng.randint(2, 3)
        ring = [m for m in self.members if m.spam == "vote_ring"]
        for day in range(50):
            for m in ring:
                d = m.spam_start.date() + timedelta(days=day)
                if d > last or rng.random() >= 0.25:
                    continue
                p = self.add_post(m, self.topic_of(m), self.at(d), None)
                for other in ring:
                    if other is m:
                        continue
                    ts = p.ts + timedelta(minutes=rng.randint(5, 60))
                    if self.upvote(other, "post", p.id, ts, None):
                        p.upvotes += 1
                    if rng.random() < 0.5:
                        self.add_comment(other, p, ts + timedelta(minutes=2), None, "Great point!")
                        cid = p.comments[-1][0]
                        for third in ring:
                            if third is not other:
                                self.upvote(third, "comment", cid, ts + timedelta(minutes=9), None)
        for m in (m for m in self.members if m.spam == "burst"):
            ts = self.at(m.spam_start.date())
            for _ in range(30):
                self.add_post(m, rng.choice(self.live_topics), ts, None)
                ts += timedelta(seconds=rng.randint(30, 180))
            for _ in range(15):
                if recent := self.recent_posts(ts):
                    self.add_comment(m, rng.choice(recent), ts, None)
                ts += timedelta(seconds=rng.randint(30, 120))
        return truth

    # ----- wrap-up -----

    def finish(self) -> None:
        """Counters, question resolution, and time order for the inserts."""
        by_id = {p.id: p for p in self.posts}
        upvotes: dict[uuid.UUID, int] = {}
        for v in self.rows["votes"]:
            upvotes[v["target_id"]] = upvotes.get(v["target_id"], 0) + 1
        questions = [p for p in self.posts if p.type == "question"]
        answered = [p for p in questions if any(c[1] is not p.author for c in p.comments)]
        share = min(1.0, 0.4 * len(questions) / len(answered)) if answered else 0.0
        resolved = {}
        for p in answered:
            if self.rng.random() < share:
                others = [c for c in p.comments if c[1] is not p.author]
                resolved[p.id] = ([c for c in others if c[3]] or others)[0][0]
        for row in self.rows["posts"]:
            p = by_id[row["id"]]
            row.update(
                comment_count=len(p.comments),
                upvote_count=upvotes.get(p.id, 0),
                is_resolved=p.id in resolved,
                resolved_comment_id=None,  # set after comments exist (FK)
            )
        self.resolved = resolved
        for row in self.rows["comments"]:
            row["upvote_count"] = upvotes.get(row["id"], 0)
        for k in ("posts", "comments", "events", "votes", "saves", "notifications"):
            key = "ts" if k == "events" else "created_at"
            self.rows[k].sort(key=lambda r, key=key: r[key])


def build(world: World, rng: random.Random, scale: Scale, password_hash: str) -> tuple[Uni, dict]:
    sim = Sim(world, rng, scale, password_hash)
    sim.make_members()
    sim.make_follows()
    sim.run_sessions()
    spam = sim.run_spam()
    sim.finish()
    return Uni(sim.rows, sim.members, spam, sim.demo), sim.resolved


def as_utc(rows: list[dict]) -> None:
    for r in rows:
        for k in ("created_at", "updated_at", "ts", "read_at", "onboarded_at"):
            if isinstance(r.get(k), datetime):
                r[k] = r[k].astimezone(UTC)
