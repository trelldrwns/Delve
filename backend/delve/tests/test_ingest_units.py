"""Pure-function tests: ID parsers, text clean-up, chunking, source parsers, rate limiting."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from delve.ingest.resolver import (
    normalise_arxiv,
    normalise_doi,
    normalise_openalex,
    parse_identifier,
)
from delve.ingest.silver import content_hash
from delve.ingest.sources import arxiv, openalex, rss, semantic_scholar
from delve.ingest.sources.base import TokenBucket
from delve.text.chunks import paper_chunks, sentence_windows
from delve.text.normalise import normalise_name, strip_html

FIX = Path(__file__).parent / "fixtures"


@pytest.mark.parametrize(
    ("raw", "want"),
    [
        ("https://doi.org/10.1000/ABC.", "10.1000/abc"),
        ("doi:10.1000/xyz-1", "10.1000/xyz-1"),
        ("info:doi/10.1371/journal.pone.0123456", "10.1371/journal.pone.0123456"),
        ("not a doi", None),
        (None, None),
    ],
)
def test_normalise_doi(raw, want):
    assert normalise_doi(raw) == want


@pytest.mark.parametrize(
    ("raw", "want"),
    [
        ("http://arxiv.org/abs/2401.01234v3", "2401.01234"),
        ("https://arxiv.org/pdf/2401.01234v2.pdf", "2401.01234"),
        ("arXiv:2401.01234", "2401.01234"),
        ("hep-th/9901001v1", "hep-th/9901001"),
        ("math.CO/0601001", "math.CO/0601001"),
        ("10.1000/abc", None),
    ],
)
def test_normalise_arxiv(raw, want):
    assert normalise_arxiv(raw) == want


def test_normalise_openalex():
    assert normalise_openalex("https://openalex.org/W2741809807") == "W2741809807"
    assert normalise_openalex("https://openalex.org/A1") == "A1"
    assert normalise_openalex(None) is None


@pytest.mark.parametrize(
    ("raw", "want"),
    [
        ("10.1000/abc", ("doi", "10.1000/abc")),
        ("https://doi.org/10.1000/ABC", ("doi", "10.1000/abc")),
        ("https://arxiv.org/abs/2401.01234v2", ("arxiv", "2401.01234")),
        ("2401.01234", ("arxiv", "2401.01234")),
        ("https://example.org/post", ("url", "https://example.org/post")),
        ("hello", ("unknown", "hello")),
    ],
)
def test_parse_identifier(raw, want):
    assert parse_identifier(raw) == want


def test_normalise_name_and_strip_html():
    assert normalise_name("Kumar, Anil") == "anil kumar"
    assert normalise_name("Ánil  Kumar") == "anil kumar"
    assert normalise_name("A. Kumar") == "a kumar"
    assert strip_html("<p>a &amp; <b>b</b></p><script>x()</script>") == "a & b"


def test_chunking():
    assert paper_chunks("T", "One. Two.", "paper") == ["T. One. Two."]
    assert paper_chunks("T", None, "article") == ["T"]
    text = "A b c. D e f. G h i. J k l."
    assert sentence_windows(text, max_words=6) == [
        "A b c. D e f.",
        "D e f. G h i.",
        "G h i. J k l.",
    ]
    # a sentence longer than the window still becomes its own chunk
    assert sentence_windows("one two three four.", max_words=2) == ["one two three four."]


def test_openalex_parse():
    works, auths, refs = openalex.parse((FIX / "openalex_search.json").read_bytes())
    w1 = works[0]
    assert w1["source_id"] == "W1001"
    assert w1["title"] == "Attention-based graph networks for molecules"  # HTML stripped
    assert w1["abstract"] == "We propose attention for graphs."  # rebuilt from inverted index
    assert (w1["doi"], w1["arxiv_id"]) == ("10.1000/gnn.1", "2401.00001")
    assert auths[0] == {
        "source_id": "W1001",
        "position": 0,
        "raw_name": "Anil Kumar",
        "author_ext_id": "A1",
        "orcid": "0000-0001-0000-0001",
    }
    assert {"source_id": "W1001", "cited_openalex_id": "W1009"} in refs


def test_arxiv_parse():
    works, auths, _ = arxiv.parse((FIX / "arxiv.xml").read_bytes())
    assert [w["arxiv_id"] for w in works] == ["2401.00001", "2402.00002"]  # version stripped
    assert works[0]["title"] == "Attention-based graph networks for molecules"
    assert works[0]["abstract"] == "We propose attention for graphs."
    assert works[0]["doi"] == "10.1000/gnn.1"
    assert works[0]["pdf_url"] == "http://arxiv.org/pdf/2401.00001v2"
    assert [a["raw_name"] for a in auths] == ["Anil Kumar", "Meera Rao", "Kumar, Anil"]


def test_rss_parse_strips_html():
    works, _, _ = rss.parse((FIX / "rss.xml").read_bytes())
    assert works[0]["title"] == "New battery chemistry"
    assert works[0]["abstract"] == "Researchers found a cheaper cathode."
    assert (works[0]["kind"], works[0]["language"], works[0]["year"]) == ("article", "en", 2026)


def test_semantic_scholar_parse_skips_unknown_ids():
    works, auths, _ = semantic_scholar.parse((FIX / "s2_batch.json").read_bytes())
    assert len(works) == 1
    assert (works[0]["doi"], works[0]["cited_by_count"]) == ("10.1000/gnn.1", 99)
    assert auths[0]["author_ext_id"] == "9001"


def test_content_hash_ignores_fetch_time():
    w = openalex.parse((FIX / "openalex_search.json").read_bytes())[0][0]
    a = content_hash(w | {"source": "openalex", "fetched_at": datetime(2026, 1, 1, tzinfo=UTC)}, [])
    b = content_hash(w | {"source": "openalex", "fetched_at": datetime(2026, 2, 1, tzinfo=UTC)}, [])
    assert a == b
    assert a != content_hash(w | {"source": "openalex", "abstract": "changed"}, [])


def test_token_bucket_waits_for_refill():
    now, slept = [0.0], []

    def sleep(s: float) -> None:
        slept.append(s)
        now[0] += s

    bucket = TokenBucket(rate=2.0, clock=lambda: now[0], sleep=sleep)
    bucket.acquire()  # burst token
    bucket.acquire()  # must wait 0.5 s
    bucket.acquire()  # and again
    assert slept == [0.5, 0.5]
    now[0] += 10  # idle: refills only up to capacity (1)
    bucket.acquire()
    bucket.acquire()
    assert slept == [0.5, 0.5, 0.5]


def test_httpx_request_urls_not_logged():
    # httpx INFO lines carry the full URL, query string (api_key) included
    import logging

    from delve.core.logging import setup_logging

    setup_logging()
    assert not logging.getLogger("httpx").isEnabledFor(logging.INFO)


def test_rss_summary_is_clipped_never_full_text():
    long = "<p>" + "word " * 400 + "</p>"
    assert len(rss._summary(long)) <= rss.MAX_SUMMARY + 2
    assert rss._summary("<p>Read more</p>") is None
