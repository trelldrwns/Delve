"""Phrase banks and text helpers for the synthetic university. Pure functions, seeded `random`."""

import random
import re
from collections import Counter

from delve.text.chunks import sentences

FIRST = [
    "Aarav",
    "Aditi",
    "Akash",
    "Ananya",
    "Anika",
    "Arjun",
    "Bhavna",
    "Chetan",
    "Deepa",
    "Devika",
    "Divya",
    "Farhan",
    "Gaurav",
    "Harini",
    "Ishaan",
    "Isha",
    "Jahnavi",
    "Karan",
    "Kavya",
    "Kiran",
    "Lakshmi",
    "Madhav",
    "Meera",
    "Mohit",
    "Nandini",
    "Naveen",
    "Neha",
    "Nikhil",
    "Nisha",
    "Pallavi",
    "Pooja",
    "Pranav",
    "Priya",
    "Rahul",
    "Rajesh",
    "Ravi",
    "Rhea",
    "Rohan",
    "Sahil",
    "Sanjana",
    "Sneha",
    "Shreya",
    "Siddharth",
    "Sunita",
    "Tanvi",
    "Tarun",
    "Uday",
    "Varun",
    "Vidya",
    "Vikram",
    "Yamini",
    "Zoya",
    "Aisha",
    "Imran",
    "Joseph",
    "Mary",
    "Thomas",
    "Gurpreet",
    "Harpreet",
    "Sameer",
    "Tejas",
    "Aparna",
    "Bharat",
    "Chitra",
    "Dhruv",
    "Esha",
    "Ganesh",
    "Hema",
    "Indira",
]
LAST = [
    "Sharma",
    "Iyer",
    "Reddy",
    "Nair",
    "Menon",
    "Rao",
    "Gupta",
    "Patel",
    "Das",
    "Banerjee",
    "Chatterjee",
    "Mukherjee",
    "Kulkarni",
    "Deshpande",
    "Joshi",
    "Pillai",
    "Hegde",
    "Shetty",
    "Bhat",
    "Kamath",
    "Naidu",
    "Varma",
    "Singh",
    "Kaur",
    "Gill",
    "Khan",
    "Siddiqui",
    "Fernandes",
    "D'Souza",
    "Mathew",
    "Kurian",
    "Verma",
    "Mishra",
    "Pandey",
    "Tiwari",
    "Saxena",
    "Agarwal",
    "Bose",
    "Sen",
    "Ghosh",
    "Chopra",
    "Malhotra",
    "Kapoor",
    "Mehta",
    "Shah",
    "Desai",
    "Pandit",
    "Krishnan",
    "Subramanian",
    "Raman",
    "Venkatesh",
    "Gowda",
]

PROGRAMMES = {
    "engineering": ("B.Tech", "M.Tech", "PhD"),
    "management": ("BBA", "MBA", "PhD"),
    "law": ("BA LLB", "LLM", "PhD"),
    "biosciences": ("B.Sc Biotechnology", "M.Sc", "PhD"),
    "natural-sciences": ("B.Sc", "M.Sc", "PhD"),
    "arts": ("BA", "MA", "PhD"),
}
YEARS = ("First-year", "Second-year", "Third-year", "Final-year")

STOP = set(
    [
        "the",
        "and",
        "for",
        "with",
        "from",
        "into",
        "over",
        "under",
        "using",
        "based",
        "via",
        "towards",
        "toward",
        "study",
        "analysis",
        "new",
        "approach",
        "approaches",
        "model",
        "models",
        "method",
        "methods",
        "data",
        "their",
        "its",
        "this",
        "that",
        "are",
        "was",
        "were",
        "has",
        "have",
        "been",
        "between",
        "among",
        "through",
        "case",
        "role",
        "effect",
        "effects",
        "impact",
        "evidence",
        "review",
        "survey",
        "large",
        "small",
        "high",
        "low",
        "deep",
        "use",
        "what",
        "how",
        "why",
        "when",
        "can",
        "does",
        "paper",
        "results",
        "learning",
        "towards",
        "towards",
        "also",
        "more",
        "less",
        "than",
        "which",
        "while",
        "within",
        "without",
        "across",
        "about",
        "after",
        "before",
    ]
)


def snippet(abstract: str | None, limit: int = 220) -> str:
    if not abstract:
        return ""
    s = sentences(abstract)[0] if sentences(abstract) else abstract
    return s if len(s) <= limit else s[: limit - 1].rsplit(" ", 1)[0] + "…"


def short_title(title: str, words: int = 6) -> str:
    w = title.split()
    return title if len(w) <= words else " ".join(w[:words]) + "…"


def keyword_bank(titles_by_topic: dict[str, list[str]], k: int = 12) -> dict[str, list[str]]:
    """Topic-specific phrase bank: title words frequent in this topic and rare elsewhere."""
    counts = {
        t: Counter(
            w
            for title in titles
            for w in set(re.findall(r"[a-z][a-z\-]{3,}", title.lower()))
            if w not in STOP
        )
        for t, titles in titles_by_topic.items()
    }
    spread = Counter(w for c in counts.values() for w in c)
    bank = {}
    for t, c in counts.items():
        ranked = sorted(c, key=lambda w: (-c[w] / spread[w] ** 1.5, w))
        bank[t] = ranked[:k] or [t.lower()]
    return bank


# ---------- posts, comments, notes ----------

DISCUSSION = (
    ("Thoughts on {short}?", 'Just read "{title}" ({year}). {snip} Curious how this holds up for '
     "{kw} in our context. Anyone else working on {topic}?"),
    ("{Topic}: what is everyone reading this week?", "I have been going through papers on {kw} "
     'and {kw2}. "{title}" stood out: {snip} Pointers to related work welcome.'),
    ("Reading group on {topic}", "Thinking of starting a fortnightly reading group on {topic} "
     '(focus: {kw}, {kw2}). First paper could be "{title}". Who is in?'),
    ("Is {kw} overhyped in {topic}?", 'Every second paper mentions {kw}. "{short}" is a good '
     "example: {snip} Is this a real shift or a trend that will fade?"),
    ("Notes from today's {topic} seminar", "Quick notes: the speaker focused on {kw} and why "
     '{kw2} still matters. They recommended "{title}" as background.'),
    ("{kw} and {kw2}: connected?", 'Reading "{short}" made me wonder whether {kw} and {kw2} '
     "are two sides of the same problem in {topic}. {snip}"),
)  # fmt: skip
QUESTION = (
    ("How do I get started with {kw}?", "I am new to {topic} and keep seeing {kw} and {kw2}. Is "
     '"{title}" a good first read, or is there a gentler introduction?'),
    ("Datasets for {kw}?", "Looking for public datasets on {kw} for a course project in {topic}. "
     '"{short}" uses one but I cannot find it. Any leads?'),
    ('Can someone explain the {kw} part of "{short}"?', 'The abstract says: "{snip}" I do not '
     "follow how {kw2} fits in. Could someone walk me through it?"),
    ("Best tools for {kw}?", "Which libraries or tools do people here use for {kw}? Working on a "
     "{topic} project and want to avoid reinventing things."),
    ("Supervisor for a {topic} project?", "I want to do a semester project on {kw} ({topic}). "
     "Which faculty here work on this? Related paper: \"{short}\"."),
)  # fmt: skip
SHARE = (
    ("{title}", "Sharing this one: {snip} Relevant for anyone in {topic}."),
    ("New on {kw}: {short}", "{snip} The section on {kw2} is worth a look."),
    ("Worth reading for {topic} folks", '"{title}" ({year}). {snip}'),
)  # fmt: skip
COMMENT = (
    'Good find. The part on {kw} reminded me of "{other}".',
    "We tried something similar for {kw} in our lab; results were mixed.",
    "+1, would join a reading group on this.",
    'Have a look at "{other}", it covers {kw} in more depth.',
    "The key assumption seems to be about {kw}. Not sure it transfers to Indian data.",
    "Interesting. How big was the evaluation set?",
    "I disagree a little: {kw} is not the bottleneck, {kw2} is.",
    "Saving this for the {topic} seminar next week.",
)  # fmt: skip
ANSWER = (
    'Start with "{other}": it explains {kw} from scratch.',
    'For data, check the datasets cited in "{other}".',
    "Prof. {faculty} works on {kw}; worth emailing them.",
    "Short version: {kw} handles the {kw2} part. The appendix of the paper has a worked example.",
)  # fmt: skip
NOTES = (
    "Use for the literature review.",
    "Check the methods section again.",
    "Cite in thesis chapter 2.",
    "Compare with the {kw} baseline.",
    "Good related-work list.",
)
COLLECTIONS = (
    "{Topic} reading list",
    "Thesis: {kw}",
    "Course project",
    "To read",
    "{Topic} seminar",
)
ASK = (
    "What are the main approaches to {kw} in {topic}?",
    "Which papers compare {kw} and {kw2}?",
    "Summarise recent work on {kw}.",
)
SPAM_URLS = (
    "https://top-essay-help.example/deal",
    "https://cheap-journal-publish.example/fast",
    "https://crypto-airdrop.example/claim",
)
SPAM_POSTS = (
    "Struggling with deadlines? Get your {topic} assignment done fast: {url}",
    "Publish in a Scopus journal in 7 days, guaranteed: {url}",
    "Free tokens for students this week only: {url}",
)
CROSSPOST = (
    "Join our national webinar on research careers this Saturday! Register now, seats are limited.",
    "Looking for 200 survey respondents, takes 5 minutes, please share widely!!",
)


def fill(template: str, rng: random.Random, ctx: dict) -> str:
    kws = ctx["kws"]
    kw, kw2 = rng.sample(kws, 2) if len(kws) > 1 else (kws[0], kws[0])
    topic = ctx["topic"]
    return template.format(
        kw=kw,
        kw2=kw2,
        topic=topic,
        Topic=topic[:1].upper() + topic[1:],
        title=ctx.get("title", ""),
        short=short_title(ctx.get("title", "")),
        snip=ctx.get("snip", ""),
        year=ctx.get("year") or "n.d.",
        other=short_title(ctx.get("other", ""), 8),
        faculty=ctx.get("faculty", ""),
        url=ctx.get("url", ""),
    ).strip()


# ---------- author name variants (planted for entity resolution) ----------

_ACCENT = str.maketrans("aeiou", "áéíóú")


def _parts(name: str) -> tuple[list[str], str]:
    toks = name.split()
    return toks[:-1], toks[-1]


def name_variants(name: str) -> dict[str, str]:
    """Every applicable variant of 'First [Middle] Last', keyed by variant type."""
    given, last = _parts(name)
    if not given:
        return {}
    inits = [g[0].upper() for g in given]
    out = {
        "initials_dotted": " ".join(f"{i}." for i in inits) + f" {last}",
        "initials_plain": " ".join(inits) + f" {last}",
        "last_comma_first": f"{last}, {' '.join(given)}",
        "uppercase": name.upper(),
    }
    first = given[0]
    if len(first) > 2:
        accented = first.translate(_ACCENT) if first.isascii() else first
        if accented != first:
            out["accent"] = " ".join([accented, *given[1:], last])
    if len(given) > 1:
        out["middle_dropped"] = f"{first} {last}"
    elif len(first) > 2:
        out["middle_added"] = f"{first} {chr(65 + sum(map(ord, last)) % 26)}. {last}"
    return {k: v for k, v in out.items() if v != name}
