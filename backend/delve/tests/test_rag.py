"""F8: citation validator, provider fallback + cache, abstention, and the SSE endpoint."""

import json
import time

import pytest
from sqlalchemy import select

from delve.core.settings import get_settings
from delve.db.models import LlmCache, RagChunk, RagLog
from delve.db.session import SessionLocal
from delve.rag import citations, service
from delve.rag.providers import PROVIDERS, Provider, Request, chain
from delve.tests.conftest import fake_embed
from delve.tests.test_social import make_paper, member

CHUNK = "Graph neural networks pass messages between neighbouring nodes. They learn node features."


def test_validator_strips_unknown_numbers():
    text, valid, invalid = citations.validate("A [2]. B [1, 7]. C [9].", 3)
    assert text == "A [2]. B [1]. C."
    assert valid == [2, 1] and invalid == [7, 9]


class Fake(Provider):
    def __init__(self, name, tokens=("ok",), fail_after=None, delay=0.0):
        self.name, self.tokens, self.fail_after = name, tokens, fail_after
        self.delay, self.calls = delay, 0
        self.first_token_s = 0.3

    @property
    def model(self):
        return f"{self.name}-m"

    def stream(self, req):
        self.calls += 1
        time.sleep(self.delay)
        for i, t in enumerate(self.tokens):
            if self.fail_after is not None and i == self.fail_after:
                raise RuntimeError("boom")
            yield t


def _req():
    return Request("q?", [], "sys", "prompt")


def test_fallback_on_error_timeout_and_reset_then_cache():
    broken = Fake("a", tokens=("half", "x"), fail_after=1)  # fails mid-answer
    slow = Fake("b", delay=1.0)  # no first token within 0.3 s
    good = Fake("c", tokens=("fine", " answer"))
    with SessionLocal() as db:
        events = list(service.generate(db, _req(), [broken, slow, good]))
        kinds = [e for e, _ in events]
        assert kinds == ["provider", "token", "reset", "provider", "provider", "token", "token",
                         "final"]  # fmt: skip
        tried = [d for e, d in events if e == "provider"]
        assert tried == [{"provider": "a", "previous": None}, {"provider": "b", "previous": "a"},
                         {"provider": "c", "previous": "b"}]  # fmt: skip
        assert events[-1][1] == {"text": "fine answer", "provider": "c", "model": "c-m",
                                 "cached": False}  # fmt: skip
        again = list(service.generate(db, _req(), [good]))
        assert again[-1][1]["cached"] is True and good.calls == 1
        assert db.scalar(select(LlmCache.response)) == "fine answer"


def test_hosted_provider_skipped_offline(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "llm_offline", True)
    assert PROVIDERS["gemini"].unavailable() == "LLM_OFFLINE is set"
    monkeypatch.setattr(s, "llm_provider_order", "gemini,ollama,extractive")
    assert [p.name for p in chain(local_only=True)] == ["ollama", "extractive"]


def _add_chunk(paper_id: str) -> None:
    with SessionLocal() as db:
        db.add(
            RagChunk(paper_id=paper_id, chunk_ix=0, text=CHUNK, embedding=fake_embed([CHUNK])[0])
        )
        db.commit()


def _sse(body: str) -> list[tuple[str, dict]]:
    out = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        out.append((lines["event"], json.loads(lines["data"])))
    return out


@pytest.fixture
def extractive_only(monkeypatch):
    monkeypatch.setattr(get_settings(), "llm_provider_order", "extractive")


def test_ask_streams_extractive_answer_with_valid_citations(extractive_only):
    pid = make_paper("Graph neural networks", "10.1/gnn")
    _add_chunk(pid)
    c = member("Asha Rao")
    r = c.post("/api/assistant/ask", json={"question": CHUNK})  # identical text: cosine 1
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    events = _sse(r.text)
    assert [e for e, _ in events] == ["passages", "provider", "token", "done"]
    passages, done = events[0][1], events[-1][1]
    assert not passages["abstained"] and passages["passages"][0]["paper_id"] == pid
    assert done["provider"] == "extractive" and done["citations"][0]["paper_id"] == pid
    assert "[1]" in done["answer"] and done["invalid"] == []
    with SessionLocal() as db:
        log = db.scalar(select(RagLog))
        assert log.user_id is not None and log.provider == "extractive" and not log.cached
    assert c.get("/api/assistant/history").json()[0]["question"] == CHUNK


def test_ask_abstains_without_calling_a_provider(extractive_only):
    _add_chunk(make_paper("Graph neural networks", "10.1/gnn"))
    c = member("Asha Rao")
    events = _sse(c.post("/api/assistant/ask", json={"question": "Mysore pak recipe"}).text)
    done = events[-1][1]
    assert [e for e, _ in events] == ["passages", "done"]
    assert done["abstained"] and done["provider"] is None
    assert done["answer"] == service.ABSTAIN_TEXT


def test_ask_requires_sign_in():
    from fastapi.testclient import TestClient

    from delve.main import app

    assert TestClient(app).post("/api/assistant/ask", json={"question": "why?"}).status_code == 401
