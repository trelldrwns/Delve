"""LLM providers behind one interface (MAIN_PROMPT §8.7 step 5), tried in LLM_PROVIDER_ORDER.

gemini      google-genai SDK, GEMINI_MODEL, thinking level GEMINI_THINKING (Gemini 3 family)
ollama      local model over Ollama's HTTP API, OLLAMA_MODEL
extractive  no LLM: the best-matching sentence of the top passages, so Ask never dead-ends

A provider falls back to the next one on: missing key or LLM_OFFLINE (skipped before calling),
any error (network, timeout, 429, 5xx), or no first token within its `first_token_s`.
"""

import json
import logging
import queue
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass

import httpx
import numpy as np

from delve.core.settings import get_settings
from delve.rag.retrieve import Passage
from delve.text import embeddings
from delve.text.chunks import sentences

log = logging.getLogger("delve.rag")
NEXT_TOKEN_S = 60.0  # a stream that stalls mid-answer counts as failed


class ProviderTimeout(Exception):
    pass


@dataclass
class Request:
    question: str
    passages: list[Passage]
    system: str
    prompt: str
    seed: int = 42


class Provider:
    name = ""
    first_token_s = 8.0  # MAIN_PROMPT §8.7: 8 s to first token

    @property
    def model(self) -> str:
        return ""

    def unavailable(self) -> str | None:
        """Why this provider is skipped without calling it, or None."""
        return None

    def stream(self, req: Request) -> Iterator[str]:
        raise NotImplementedError


class Gemini(Provider):
    name = "gemini"

    @property
    def model(self) -> str:
        return get_settings().gemini_model

    def unavailable(self) -> str | None:
        s = get_settings()
        if s.llm_offline:
            return "LLM_OFFLINE is set"
        if not s.gemini_api_key:
            return "no GEMINI_API_KEY"
        return None

    def stream(self, req: Request) -> Iterator[str]:
        from google import genai
        from google.genai import types

        s = get_settings()
        client = genai.Client(
            api_key=s.gemini_api_key,
            # no SDK retries: a failure falls back to the next provider instead of waiting
            http_options=types.HttpOptions(
                timeout=int(NEXT_TOKEN_S * 1000), retry_options=types.HttpRetryOptions(attempts=1)
            ),
        )
        config = types.GenerateContentConfig(
            system_instruction=req.system,
            temperature=0,
            seed=req.seed,
            thinking_config=types.ThinkingConfig(thinking_level=s.gemini_thinking),
        )
        for chunk in client.models.generate_content_stream(
            model=s.gemini_model, contents=req.prompt, config=config
        ):
            if chunk.text:
                yield chunk.text


class Ollama(Provider):
    name = "ollama"
    # CPU prompt evaluation of 6 passages (~1k tokens) plus a cold model load takes far longer
    # than a hosted model's 8 s; the local model gets a longer first-token budget
    first_token_s = 60.0

    @property
    def model(self) -> str:
        return get_settings().ollama_model

    def stream(self, req: Request) -> Iterator[str]:
        s = get_settings()
        body = {
            "model": s.ollama_model,
            "system": req.system,
            "prompt": req.prompt,
            "stream": True,
            "options": {"temperature": 0, "seed": req.seed},
        }
        timeout = httpx.Timeout(NEXT_TOKEN_S, connect=2.0)
        url = f"{s.ollama_base_url.rstrip('/')}/api/generate"
        with httpx.stream("POST", url, json=body, timeout=timeout) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if not line:
                    continue
                msg = json.loads(line)
                if msg.get("error"):
                    raise RuntimeError(msg["error"])
                if msg.get("response"):
                    yield msg["response"]
                if msg.get("done"):
                    return


class Extractive(Provider):
    name = "extractive"
    first_token_s = 30.0  # embeds the passages' sentences locally

    @property
    def model(self) -> str:
        return "top-sentences"

    def stream(self, req: Request) -> Iterator[str]:
        yield summarise(req.question, req.passages)


def summarise(question: str, passages: list[Passage], n: int = 3) -> str:
    """For each of the top `n` passages, the sentence closest to the question, cited."""
    picks = []
    for p in passages[:n]:
        sents = sentences(p.text) or [p.text]
        # chunks start with "Title." and the title is always close to the question: skip it
        body = [s for s in sents if s.rstrip(".").strip() != p.title.rstrip(".").strip()]
        sents = body or sents
        vecs = np.array(embeddings.embed([question, *sents]))
        best = int(np.argmax(vecs[1:] @ vecs[0]))
        picks.append(f"• {sents[best].strip()} [{p.n}]")
    head = "No language model is available right now. The closest passages in the library say:"
    return "\n\n".join([head, *picks])


PROVIDERS: dict[str, Provider] = {p.name: p for p in (Gemini(), Ollama(), Extractive())}


def chain(local_only: bool = False) -> list[Provider]:
    """Providers in LLM_PROVIDER_ORDER; `local_only` drops hosted ones ("Regenerate with local")."""
    names = [n.strip() for n in get_settings().llm_provider_order.split(",") if n.strip()]
    out = [PROVIDERS[n] for n in names if n in PROVIDERS]
    return [p for p in out if not (local_only and p.name == "gemini")]


def with_timeouts(make: Callable[[], Iterator[str]], first_s: float) -> Iterator[str]:
    """Run a provider stream in a thread; raise ProviderTimeout if no token arrives in time.

    shortcut: a timed-out thread is abandoned (daemon) and finishes its request in the
    background; fine for one API process, use async clients if that ever matters.
    """
    q: queue.Queue = queue.Queue()

    def work() -> None:
        try:
            for tok in make():
                q.put(("tok", tok))
            q.put(("end", None))
        except Exception as e:  # handed to the caller, which falls back
            q.put(("err", e))

    threading.Thread(target=work, daemon=True).start()
    wait = first_s
    while True:
        try:
            kind, value = q.get(timeout=wait)
        except queue.Empty:
            raise ProviderTimeout(f"no token within {wait:.0f}s") from None
        if kind == "end":
            return
        if kind == "err":
            raise value
        wait = NEXT_TOKEN_S
        yield value
