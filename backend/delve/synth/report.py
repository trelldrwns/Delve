"""Ground-truth files (ground_truth/*.csv + README.md) and the synth sanity figures."""

import csv
from datetime import date, timedelta
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from delve.synth.university import LULL, Scale  # noqa: E402

# reference palette from the dataviz skill (validated categorical order, light surface)
SURFACE, INK, INK_2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
SERIES = ("#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300")


def _csv(path: Path, rows: list[dict], cols: list[str]) -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def topic_daily(db: Session, slug: str) -> dict:
    """Daily topic activity (IST): posts tagged with it + saves, clicks and views of its papers."""
    rows = db.execute(
        text(
            "with t as (select id from topics where slug = :slug), a as ("
            " select p.created_at as ts from posts p join post_topics pt on pt.post_id = p.id"
            "  where pt.topic_id = (select id from t) and p.is_synthetic"
            " union all"
            " select e.ts from events e join paper_topics pt on pt.paper_id = e.entity_id"
            "  where e.type in ('save', 'search_click', 'view_paper')"
            "  and pt.topic_id = (select id from t) and e.is_synthetic) "
            "select (ts at time zone 'Asia/Kolkata')::date, count(*) from a group by 1"
        ),
        {"slug": slug},
    ).all()
    return dict(rows)


def observed_ratio(daily: dict, start: date, days: int) -> float:
    """Mean daily count in the spike window over the mean of the 28 days before it."""
    window = [daily.get(start + timedelta(days=i), 0) for i in range(days)]
    base = [daily.get(start - timedelta(days=i), 0) for i in range(1, 29)]
    return round((sum(window) / days) / max(sum(base) / 28, 1e-9), 2)


def write_truth(db: Session, out: Path, planted, spam: list[dict], scale: Scale,
                seed: int) -> dict:  # fmt: skip
    out.mkdir(parents=True, exist_ok=True)
    _csv(out / "duplicates.csv", planted.duplicates,
         ["dup_paper_source_id", "true_canonical_id", "variant_type", "dup_title",
          "original_title"])  # fmt: skip
    _csv(out / "author_variants.csv", planted.author_variants,
         ["raw_name", "source", "true_author_id", "source_id", "position", "variant_type",
          "original_name", "not_author_id"])  # fmt: skip
    _csv(out / "spam_accounts.csv", spam, ["user_id", "handle", "behaviour", "start_day"])
    spikes = [
        {
            "topic": s.topic,
            "start_day": s.start.isoformat(),
            "duration_days": s.days,
            "magnitude": s.magnitude,
            "shape": s.shape,
            "start_weekday": s.start.strftime("%a"),
            "observed_ratio": observed_ratio(topic_daily(db, s.topic), s.start, s.days),
        }
        for s in scale.spikes
    ]
    _csv(out / "spikes.csv", spikes, list(spikes[0]) if spikes else ["topic"])
    homonyms = sum(r["variant_type"] == "homonym" for r in planted.author_variants)
    (out / "README.md").write_text(
        README.format(
            seed=seed,
            n_dups=len(planted.duplicates),
            n_variants=len(planted.author_variants) - homonyms,
            n_homonyms=homonyms,
            n_spam=len(spam),
            start=scale.start,
            end=scale.end,
            lull=f"{LULL[0]} to {LULL[1]}",
        )
    )
    return {
        "duplicates": len(planted.duplicates),
        "author_variants": len(planted.author_variants) - homonyms,
        "homonym_traps": homonyms,
        "spam_accounts": len(spam),
        "spikes": len(spikes),
    }


README = """# Planted ground truth

Written by `make synth` (`python -m delve.synth --seed {seed}`); do not edit by hand. Rerunning
with the same seed on the same seed corpus rewrites these files byte for byte.

Stable IDs: papers are `source:source_id` (e.g. `openalex:W123`, `user:synth-dup-001`), because
database UUIDs are regenerated on every seed. Authors are `openalex:A123`, or
`synth:homonym-NN` for a planted person who exists only in the synthetic data.

## duplicates.csv ({n_dups} rows)

Each row is a synthetic record that is the same work as a real OpenAlex paper. The records are
written to bronze as one `user`-source object (`bronze/user/2026/11/15/synth/00000.json`) and go
through bronze -> silver -> Postgres like any other source. Variant types:

| variant_type | What changes |
|---|---|
| `casing_punct` | case (lower/title/upper) plus a punctuation change |
| `subtitle_dropped` | the part after the colon is removed |
| `subtitle_added` | a subtitle such as ": An Empirical Study" is appended |
| `preprint_title` | one interior word removed (or "Towards ..."), year - 1, venue arXiv |
| `missing_doi` | same title and abstract, no identifiers |
| `different_source_id` | same paper and DOI/arXiv ID under another source ID |

Only `different_source_id` keeps an identifier, so exact-ID canonicalisation already merges those
at load time (their source row joins the real paper). Every other variant is a separate
`papers` row with `is_synthetic = true`, for MinHash + LSH to find (phase 5). Evaluate at the
source-record level: `dup_paper_source_id` should end up on the paper that holds
`true_canonical_id`.

## author_variants.csv ({n_variants} variants + {n_homonyms} homonym traps)

Variants ride on the duplicate records above: an author's name on the planted record is
rewritten (`initials_dotted` "A. Kumar", `initials_plain` "A Kumar", `last_comma_first`
"Kumar, Anil", `accent`, `uppercase`, `middle_dropped`, `middle_added`). `source_id` +
`position` locate the authorship; `true_author_id` is the real author it must resolve to.

Homonym traps (`variant_type = homonym`) are {n_homonyms} synthetic working papers in a
different school's field, written by a *different person* who shares a real author's exact
name (`not_author_id`), with synthetic co-authors. An exact-name matcher merges them; a correct
resolver must not.

## spam_accounts.csv ({n_spam} accounts)

Normal-looking student profiles (school, bio, interests, some ordinary sessions) that turn
abusive from `start_day`:

| behaviour | What it does |
|---|---|
| `link_spam` (2) | ~40 days of promo posts with `*.example` links in unrelated topics, |
|  | plus link comments on others' posts; each follows 30 members |
| `duplicate_crosspost` (2) | the same announcement posted to 3-4 topics at once every 2-3 days |
| `vote_ring` (3) | follow each other; upvote every ring post and comment within an hour |
|  | and reply "Great point!" |
| `burst` (1) | 30 posts and 15 comments inside about an hour, on one day |

## spikes.csv

Topic spikes on top of the normal activity, from {start} to {end}. On spike days extra sessions
are forced onto the topic (mostly by members who follow it), so posts tagged with it, saves of its
papers and searches for it rise by `magnitude` times the topic's expected daily session volume,
floored at 5% of all daily sessions so a niche topic still gets a visible spike. `shape = ramp`
rises linearly to the magnitude over the duration. `observed_ratio` is what actually landed:
mean daily topic activity in the window over the mean of the 28 days before (posts tagged +
saves, clicks and views of the topic's papers). Starts fall on weekdays and weekends on purpose
(see `start_weekday`).

## Activity model (for reading the other files)

- Weekday weights Mon-Sun 1.0, 1.05, 1.05, 1.0, 0.9, 0.55, 0.45; mid-semester exam lull {lull}
  at 0.45 times.
- Sessions per day scale with the number of members who have joined; each session picks one
  topic (90% from the member's interests) and may search, click, view and save papers (Zipf-like
  popularity by citations within the topic), browse recent posts (upvote, comment, follow), post,
  or ask the assistant.
- Every row is in the app's own tables with `is_synthetic = true`.
"""


# ---------- figures ----------


def _style(ax, title: str) -> None:
    ax.set_facecolor(SURFACE)
    ax.set_title(title, loc="left", fontsize=11, color=INK)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=INK_2, labelsize=8)
    ax.grid(axis="y", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)


def figures(db: Session, out: Path, scale: Scale) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 9, "figure.facecolor": SURFACE})
    written = []

    # 1. activity by week + weekday profile
    weeks = db.execute(
        text(
            "select date_trunc('week', ts at time zone 'Asia/Kolkata')::date, count(*) "
            "from events where is_synthetic group by 1 order by 1"
        )
    ).all()
    wd = dict(
        db.execute(
            text(
                "select extract(isodow from ts at time zone 'Asia/Kolkata')::int, count(*) "
                "from events where is_synthetic group by 1"
            )
        ).all()
    )
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 3.6), gridspec_kw={"width_ratios": [3, 1]})
    _style(a, "Synthetic events per week")
    a.axvspan(LULL[0], LULL[1] + timedelta(days=1), color=GRID, alpha=0.7, linewidth=0)
    a.text(LULL[0], 0, " exam lull", color=INK_2, fontsize=8, va="bottom")
    a.plot([w for w, _ in weeks], [n for _, n in weeks], color=SERIES[0], linewidth=2)
    _style(b, "By weekday")
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    b.bar(days, [wd.get(i + 1, 0) for i in range(7)], color=SERIES[0], width=0.7)
    fig.tight_layout()
    fig.savefig(out / "synth_activity_by_week.png", dpi=150)
    plt.close(fig)
    written.append("synth_activity_by_week.png")

    # 2. by school: events and members by role
    ev = db.execute(
        text(
            "select coalesce(s.name, '(no school)'), count(*) from events e "
            "join users u on u.id = e.user_id left join schools s on s.id = u.school_id "
            "where e.is_synthetic group by 1 order by 2"
        )
    ).all()
    roles = db.execute(
        text(
            "select s.name, u.role, count(*) from users u join schools s on s.id = u.school_id "
            "where u.is_synthetic group by 1, 2"
        )
    ).all()
    names = [n for n, _ in ev if n != "(no school)"]
    short = [n.replace("School of ", "") for n in names]
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 3.8), sharey=True)
    _style(a, "Events by member's school")
    a.grid(axis="y", visible=False)
    a.grid(axis="x", color=GRID, linewidth=0.6)
    counts = dict(ev)
    a.barh(short, [counts[n] for n in names], color=SERIES[0], height=0.6)
    _style(b, "Members by role")
    b.grid(axis="y", visible=False)
    b.grid(axis="x", color=GRID, linewidth=0.6)
    by = {(s, r): c for s, r, c in roles}
    left = [0] * len(names)
    for i, role in enumerate(("student", "faculty", "researcher")):
        vals = [by.get((n, role), 0) for n in names]
        b.barh(short, vals, left=left, color=SERIES[i], height=0.6, label=role,
               edgecolor=SURFACE, linewidth=1)  # fmt: skip
        left = [x + v for x, v in zip(left, vals, strict=True)]
    b.legend(frameon=False, fontsize=8, loc="lower right", labelcolor=INK_2)
    fig.tight_layout()
    fig.savefig(out / "synth_activity_by_school.png", dpi=150)
    plt.close(fig)
    written.append("synth_activity_by_school.png")

    # 3. planted spikes: daily topic activity (tagged posts + saves + searches of its papers)
    spikes = list(scale.spikes)
    if spikes:
        fig, axes = plt.subplots(len(spikes), 1, figsize=(11, 1.7 * len(spikes)), sharex=True)
        axes = axes if len(spikes) > 1 else [axes]
        for ax, sp in zip(axes, spikes, strict=True):
            counts = topic_daily(db, sp.topic)
            _style(ax, f"{sp.topic}  (planted {sp.start}, {sp.days} d, x{sp.magnitude:g}, "
                       f"{sp.shape})")  # fmt: skip
            ax.axvspan(sp.start, sp.start + timedelta(days=sp.days), color=GRID, alpha=0.8,
                       linewidth=0)  # fmt: skip
            days = [  # zero-filled: a missing day is a zero, not a gap to bridge
                scale.start + timedelta(days=i) for i in range((scale.end - scale.start).days + 1)
            ]
            ax.plot(days, [counts.get(d, 0) for d in days], color=SERIES[1], linewidth=1.5)
            ax.set_ylim(bottom=0)
        fig.tight_layout()
        fig.savefig(out / "synth_spikes.png", dpi=150)
        plt.close(fig)
        written.append("synth_spikes.png")
    return written
