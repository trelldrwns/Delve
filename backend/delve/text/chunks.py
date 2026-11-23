"""RAG chunking (MAIN_PROMPT §8.7): an abstract is one chunk; longer article text is split into
sentence windows of about 200 tokens with a one-sentence overlap."""

import re

MAX_WORDS = 150  # ~200 word-piece tokens for English prose


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


def sentence_windows(text: str, max_words: int = MAX_WORDS, overlap: int = 1) -> list[str]:
    sents = sentences(text)
    chunks: list[str] = []
    start = 0
    while start < len(sents):
        end, words = start, 0
        while end < len(sents) and (end == start or words + len(sents[end].split()) <= max_words):
            words += len(sents[end].split())
            end += 1
        chunks.append(" ".join(sents[start:end]))
        if end >= len(sents):
            break
        start = max(end - overlap, start + 1)
    return chunks


def paper_chunks(title: str, body: str | None, kind: str) -> list[str]:
    """Chunk texts for one paper. The first chunk always carries the title."""
    if not body:
        return [title]
    if kind == "paper":
        return [f"{title}. {body}"]
    windows = sentence_windows(body)
    return [f"{title}. {windows[0]}", *windows[1:]]
