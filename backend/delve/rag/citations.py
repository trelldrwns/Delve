"""Citation validator (MAIN_PROMPT §8.7 step 7): parse `[n]` / `[n, m]` markers, drop any number
that doesn't map to a retrieved passage, and report what was dropped."""

import re

MARKER = re.compile(r"\[(\d+(?:\s*[,;]\s*\d+)*)\]")


def validate(answer: str, n_passages: int) -> tuple[str, list[int], list[int]]:
    """(cleaned answer, valid numbers in first-use order, invalid numbers that were removed)."""
    valid: list[int] = []
    invalid: list[int] = []

    def fix(m: re.Match) -> str:
        nums = [int(x) for x in re.split(r"\s*[,;]\s*", m.group(1))]
        keep = [n for n in nums if 1 <= n <= n_passages]
        invalid.extend(n for n in nums if n not in keep)
        valid.extend(n for n in keep if n not in valid)
        return "".join(f"[{n}]" for n in keep)

    cleaned = MARKER.sub(fix, answer)
    cleaned = re.sub(r"[ \t]+([.,;:])", r"\1", cleaned)  # "claim [9]." -> "claim ." -> "claim."
    return cleaned.strip(), valid, invalid
