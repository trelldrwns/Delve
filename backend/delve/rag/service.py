"""Ask Delve end to end (MAIN_PROMPT §8.7): retrieve, abstain or generate through the provider
chain, validate citations, cache, log. `ask` yields (event, data) pairs that the API sends as SSE:

passages  {passages, abstained}            first, before any generation
provider  {provider, previous}             before each provider is tried; `previous` failed
token     {text}                           streamed answer text
reset     {provider}                       a provider failed mid-answer; clear and wait for the next
done      {answer, citations, invalid, provider, model, latency_ms, cached, abstained, log_id}
"""

import hashlib
import logging
import re
import time
import uuid
from collections.abc import Iterator

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from delve.db.models import LlmCache, RagLog
from delve.rag import citations, prompt
from delve.rag.providers import Provider, Request, chain, with_timeouts
from delve.rag.retrieve import Passage, retrieve, should_abstain
from delve.text import embeddings

log = logging.getLogger("delve.rag")
ABSTAIN_TEXT = "I couldn't find enough in the library to answer that."
PROMPT_VERSION = "v2"  # bump when SYSTEM or the passage layout changes, so cached answers expire


def normalise(question: str) -> str:
    return re.sub(r"\s+", " ", question.lower()).strip().rstrip("?.! ")


def cache_key(question: str, passages: list[Passage], provider: str, model: str) -> str:
    ids = ",".join(str(p.chunk_id) for p in passages)
    raw = "|".join((PROMPT_VERSION, normalise(question), ids, provider, model))
    return hashlib.sha256(raw.encode()).hexdigest()


def generate(db: Session, req: Request, providers: list[Provider]) -> Iterator[tuple[str, dict]]:
    """Token events from the first provider that works; ends with ("final", {...})."""
    errors: list[str] = []
    previous: str | None = None  # the provider that just failed, for the "trying X" status line
    for p in providers:
        if reason := p.unavailable():
            log.info("rag provider skipped", extra={"provider": p.name, "reason": reason})
            continue
        yield "provider", {"provider": p.name, "previous": previous}
        key = cache_key(req.question, req.passages, p.name, p.model)
        cacheable = p.name != "extractive"  # deterministic and local: nothing to protect
        if cacheable and (hit := db.get(LlmCache, key)):
            yield "token", {"text": hit.response}
            yield "final", {"text": hit.response, "provider": p.name, "model": p.model,
                            "cached": True}  # fmt: skip
            return
        parts: list[str] = []
        try:
            for tok in with_timeouts(lambda p=p: p.stream(req), p.first_token_s):
                parts.append(tok)
                yield "token", {"text": tok}
        except Exception as e:
            reason = f"{type(e).__name__} {getattr(e, 'code', '') or ''}".strip()
            errors.append(f"{p.name}: {reason}")
            log.warning("rag provider failed", extra={"provider": p.name, "error": reason})
            if parts:
                yield "reset", {"provider": p.name}
            previous = p.name
            continue
        text = "".join(parts).strip()
        if not text:
            previous = p.name
            continue
        if cacheable:
            db.execute(
                insert(LlmCache)
                .values(key_hash=key, provider=p.name, model=p.model, response=text)
                .on_conflict_do_nothing()
            )
            db.commit()
        yield "final", {"text": text, "provider": p.name, "model": p.model, "cached": False}
        return
    # extractive always answers, so this only happens with a forced provider list (evaluation)
    raise RuntimeError("; ".join(errors) or "no provider produced an answer")


def ask(
    db: Session,
    question: str,
    user_id: uuid.UUID | None = None,
    local_only: bool = False,
    providers: list[Provider] | None = None,
    retrieval: bool = True,
) -> Iterator[tuple[str, dict]]:
    """`providers` overrides the chain and `retrieval=False` is the no-retrieval baseline
    (both evaluation only)."""
    t0 = time.perf_counter()
    question = question.strip()
    passages = retrieve(db, question, embeddings.embed([question])[0]) if retrieval else []
    abstained = retrieval and should_abstain(passages)
    yield "passages", {"passages": [p.public() for p in passages], "abstained": abstained}

    final = {"text": ABSTAIN_TEXT, "provider": None, "model": None, "cached": False}
    if not abstained:
        req = (
            Request(question, passages, prompt.SYSTEM, prompt.build(question, passages))
            if retrieval
            else Request(question, [], prompt.SYSTEM_NO_RETRIEVAL, question)
        )
        for event, data in generate(db, req, providers or chain(local_only)):
            if event == "final":
                final = data
            else:
                yield event, data

    answer, valid, invalid = citations.validate(final["text"], len(passages))
    by_n = {p.n: p for p in passages}
    cited = [{"n": n, "paper_id": str(by_n[n].paper_id), "title": by_n[n].title} for n in valid]
    latency = int((time.perf_counter() - t0) * 1000)
    row = RagLog(
        user_id=user_id,
        question=question,
        retrieved=[
            {
                "n": p.n,
                "chunk_id": str(p.chunk_id),
                "paper_id": str(p.paper_id),
                "sim": round(p.sim, 4),
                "rrf": round(p.rrf, 5),
            }
            for p in passages
        ],
        answer=answer,
        citations=[
            *({**c, "valid": True} for c in cited),
            *({"n": n, "valid": False} for n in invalid),
        ],
        provider=final["provider"],
        model=final["model"],
        latency_ms=latency,
        abstained=abstained,
        cached=final["cached"],
    )
    db.add(row)
    db.commit()
    yield (
        "done",
        {
            "answer": answer,
            "citations": cited,
            "invalid": invalid,
            "provider": final["provider"],
            "model": final["model"],
            "latency_ms": latency,
            "cached": final["cached"],
            "abstained": abstained,
            "log_id": str(row.id),
        },
    )


def collect(events: Iterator[tuple[str, dict]]) -> dict:
    """Run `ask` to the end (evaluation): the `done` payload plus the passages."""
    out: dict = {}
    for event, data in events:
        if event in ("passages", "done"):
            out |= data
    return out
