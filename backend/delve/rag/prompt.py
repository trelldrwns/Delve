"""Prompt builder (MAIN_PROMPT §8.7 step 4): a system instruction, the numbered passages
(title, year, authors, text), then the question. No chat history in v1."""

from delve.rag.retrieve import Passage

SYSTEM = (
    "You are Ask Delve, the research assistant of the Chanakya University library. "
    "Answer the question using ONLY the numbered passages below. "
    "Cite every claim with the number of the passage that supports it in square brackets, "
    "like [2]; use [1][3] for several. Never cite a number that is not in the list. "
    "Write the answer itself: do not refer to the passages in your prose "
    "(never write 'According to passage [1]' or 'The passages say'); the brackets are enough. "
    "Be concise: at most 150 words, plain prose, no headings. "
    "If the passages do not contain enough to answer, say so in one sentence and do not guess."
)

# no-retrieval baseline (evaluation only): the same model answering from its own knowledge
SYSTEM_NO_RETRIEVAL = (
    "You are a research assistant. Answer the question concisely, in at most 150 words. "
    "If you do not know, say so in one sentence and do not guess."
)


def passage_block(p: Passage) -> str:
    authors = ", ".join(p.authors) + (" et al." if len(p.authors) == 3 else "")
    head = f"[{p.n}] {p.title}" + (f" ({p.year})" if p.year else "")
    return "\n".join(x for x in (head, authors, p.text) if x)


def build(question: str, passages: list[Passage]) -> str:
    blocks = "\n\n".join(passage_block(p) for p in passages)
    return f"Passages:\n\n{blocks}\n\nQuestion: {question}"
