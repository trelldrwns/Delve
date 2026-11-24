"""Association rules with FP-Growth (`mlxtend`) on save baskets (MAIN_PROMPT §8.5).

A basket is one member's saved papers, or one collection's papers. Saves are sparse (about 13
per member), so `min_support` is an absolute count of 3 baskets: a collection is a subset of its
owner's basket, so 2 could come from one person; 3 needs at least two members. Only rules with
one consequent and lift > 1 are kept: "members who saved A (and B) also saved C".
"""

from collections import defaultdict
from dataclasses import dataclass

import numpy as np
import pandas as pd
from mlxtend.frequent_patterns import association_rules, fpgrowth

MIN_COUNT = 3  # baskets
MAX_LEN = 3  # itemset size: antecedents of 1 or 2 papers
MIN_CONFIDENCE = 0.1


@dataclass(frozen=True)
class Rule:
    antecedent: frozenset[int]
    consequent: int
    support: float
    confidence: float
    lift: float


def mine(baskets: list[set[int]]) -> tuple[list[Rule], int]:
    """Rules over paper indexes, strongest first, plus the frequent-itemset count."""
    baskets = [b for b in baskets if len(b) >= 2]
    if len(baskets) < MIN_COUNT:
        return [], 0
    items = sorted(set().union(*baskets))
    col = {p: k for k, p in enumerate(items)}
    onehot = np.zeros((len(baskets), len(items)), dtype=bool)
    for r, b in enumerate(baskets):
        onehot[r, [col[p] for p in b]] = True
    df = pd.DataFrame(onehot, columns=items)
    itemsets = fpgrowth(
        df, min_support=MIN_COUNT / len(baskets), use_colnames=True, max_len=MAX_LEN
    )
    if len(itemsets) == 0 or itemsets["itemsets"].map(len).max() < 2:
        return [], len(itemsets)
    ar = association_rules(
        itemsets, len(baskets), metric="confidence", min_threshold=MIN_CONFIDENCE
    )
    rules = [
        Rule(frozenset(int(x) for x in a), int(next(iter(c))), float(s), float(cf), float(lf))
        for a, c, s, cf, lf in zip(
            ar["antecedents"], ar["consequents"], ar["support"], ar["confidence"], ar["lift"],
            strict=True,
        )
        if len(c) == 1 and lf > 1
    ]  # fmt: skip
    rules.sort(
        key=lambda r: (-r.confidence, -r.lift, -r.support, sorted(r.antecedent), r.consequent)
    )
    return rules, len(itemsets)


def by_item(rules: list[Rule]) -> dict[int, list[Rule]]:
    """Index rules by each antecedent paper, so a member's saves find their rules quickly."""
    out: dict[int, list[Rule]] = defaultdict(list)
    for r in rules:
        for a in r.antecedent:
            out[a].append(r)
    return dict(out)
