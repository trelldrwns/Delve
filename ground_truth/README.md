# Planted ground truth

Written by `make synth` (`python -m delve.synth --seed 42`); do not edit by hand. Rerunning
with the same seed on the same seed corpus rewrites these files byte for byte.

Stable IDs: papers are `source:source_id` (e.g. `openalex:W123`, `user:synth-dup-001`), because
database UUIDs are regenerated on every seed. Authors are `openalex:A123`, or
`synth:homonym-NN` for a planted person who exists only in the synthetic data.

## duplicates.csv (80 rows)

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

## author_variants.csv (100 variants + 15 homonym traps)

Variants ride on the duplicate records above: an author's name on the planted record is
rewritten (`initials_dotted` "A. Kumar", `initials_plain` "A Kumar", `last_comma_first`
"Kumar, Anil", `accent`, `uppercase`, `middle_dropped`, `middle_added`). `source_id` +
`position` locate the authorship; `true_author_id` is the real author it must resolve to.

Homonym traps (`variant_type = homonym`) are 15 synthetic working papers in a
different school's field, written by a *different person* who shares a real author's exact
name (`not_author_id`), with synthetic co-authors. An exact-name matcher merges them; a correct
resolver must not.

## spam_accounts.csv (8 accounts)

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

Topic spikes on top of the normal activity, from 2026-05-16 to 2026-11-15. On spike days extra sessions
are forced onto the topic (mostly by members who follow it), so posts tagged with it, saves of its
papers and searches for it rise by `magnitude` times the topic's expected daily session volume,
floored at 5% of all daily sessions so a niche topic still gets a visible spike. `shape = ramp`
rises linearly to the magnitude over the duration. `observed_ratio` is what actually landed:
mean daily topic activity in the window over the mean of the 28 days before (posts tagged +
saves, clicks and views of the topic's papers). Starts fall on weekdays and weekends on purpose
(see `start_weekday`).

## Activity model (for reading the other files)

- Weekday weights Mon-Sun 1.0, 1.05, 1.05, 1.0, 0.9, 0.55, 0.45; mid-semester exam lull 2026-09-21 to 2026-10-04
  at 0.45 times.
- Sessions per day scale with the number of members who have joined; each session picks one
  topic (90% from the member's interests) and may search, click, view and save papers (Zipf-like
  popularity by citations within the topic), browse recent posts (upvote, comment, follow), post,
  or ask the assistant.
- Every row is in the app's own tables with `is_synthetic = true`.
