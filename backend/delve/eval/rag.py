"""Ask Delve evaluation (MAIN_PROMPT §9): `python -m delve.eval rag`.

Dataset `eval/datasets/rag_qa.jsonl`: 40 answerable questions written from one sampled paper per
topic (+2), each with its expected source, and 10 unanswerable ones; 20 dev / 30 test.

1. Retrieval Recall@6 (expected source among the six passages), every question.
2. Abstention threshold on the best passage cosine, tuned on dev (balanced accuracy), reported
   on test. `production_matches_tuned` checks `rag.retrieve.ABSTAIN_SIM`.
3. Generation on test with each provider forced alone (gemini, ollama, extractive) and the
   no-retrieval Gemini baseline. Every call goes through `llm_cache`, so a re-run costs no quota;
   latency comes from `rag_logs` rows that were real calls (cached = false).
4. Manual faithfulness (1-3) and citation precision on a 20-answer sample, read from
   `eval/datasets/rag_faithfulness.csv`; the runner writes new rows with blank scores.
"""

import copy
import csv
import json
import random
import re
import time
from collections import Counter

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from delve.db.models import Paper, PaperSource, RagLog
from delve.eval.common import SEED, datasets_dir, mean, percentile, write
from delve.rag import retrieve as rr
from delve.rag import service
from delve.rag.providers import PROVIDERS
from delve.text import embeddings

CONFIGS = {  # name: (provider, retrieval)
    "gemini": ("gemini", True),
    "ollama": ("ollama", True),
    "extractive": ("extractive", True),
    "gemini_no_retrieval": ("gemini", False),
}
EVAL_FIRST_TOKEN_S = 60.0
GEMINI_GAP_S = 13.0  # free tier: ~5 requests/min seen on Flash (429 RESOURCE_EXHAUSTED at 6.5 s)
# a refusal, looked for in the answer's first sentence only ("insufficient funds" later in a
# real answer is not one)
INSUFFICIENT = re.compile(
    r"couldn.t find enough|do(?:es)? not (?:contain|provide|mention|include)|not enough information"
    r"|insufficient (?:information|evidence|context|detail)|cannot answer|can.t answer|don.t know"
    r"|do not know|no information|not mentioned|unable to (?:answer|find)"
    r"|(?:do not|don.t) have (?:access|information|enough)"
    r"|isn.t (?:mentioned|covered)|no (?:relevant )?passages?",
    re.I,
)


def refuses(answer: str) -> bool:
    first = re.split(r"(?<=[.!?])\s", answer.strip(), maxsplit=1)[0]
    return bool(INSUFFICIENT.search(first))


FAITH_FIELDS = ["id", "config", "question", "answer", "cited", "faithfulness",
                "citations_total", "citations_supported", "rater"]  # fmt: skip


def _canonical(db: Session, key: str):
    source, source_id = key.split(":", 1)
    pid = db.scalar(
        select(PaperSource.paper_id).where(
            PaperSource.source == source, PaperSource.source_id == source_id
        )
    )
    while pid is not None and (p := db.get(Paper, pid)) is not None and p.merged_into:
        pid = p.merged_into
    return pid


def _tune(rows: list[dict]) -> tuple[float, float]:
    """Threshold with the best balanced accuracy on `rows`; ties -> the lowest (abstain least).

    The dataset's questions paraphrase abstracts, so answerable similarities run higher than
    members' vaguer questions; the lowest tied threshold keeps those answerable."""
    grid = [round(0.20 + 0.01 * i, 2) for i in range(41)]
    scores = [_balanced(rows, t) for t in grid]
    best = max(scores)
    return next(t for t, s in zip(grid, scores, strict=True) if s == best), best


def _balanced(rows: list[dict], t: float) -> float:
    ans = [r["top_sim"] >= t for r in rows if r["answerable"]]
    un = [r["top_sim"] < t for r in rows if not r["answerable"]]
    return (mean(ans) + mean(un)) / 2


def _abstain_stats(rows: list[dict], t: float) -> dict:
    tp = sum(1 for r in rows if not r["answerable"] and r["top_sim"] < t)  # correctly abstained
    fp = sum(1 for r in rows if r["answerable"] and r["top_sim"] < t)
    fn = sum(1 for r in rows if not r["answerable"] and r["top_sim"] >= t)
    return {
        "balanced_accuracy": _balanced(rows, t),
        "accuracy": mean([(r["top_sim"] < t) != r["answerable"] for r in rows]),
        "abstain_precision": tp / (tp + fp) if tp + fp else 0.0,
        "abstain_recall": tp / (tp + fn) if tp + fn else 0.0,
    }


def _generate(db: Session, items: list[dict], provider: str, retrieval: bool) -> list[dict]:
    # answer quality is measured here, so a slow first token is waited for, not a fallback;
    # the app keeps its 8 s budget (latency is reported separately)
    p = copy.copy(PROVIDERS[provider])
    p.first_token_s = max(p.first_token_s, EVAL_FIRST_TOKEN_S)
    out = []
    for it in items:
        t0 = time.monotonic()
        try:
            r = service.collect(service.ask(db, it["question"], providers=[p], retrieval=retrieval))
        except RuntimeError as e:  # the provider failed; the next run retries (nothing cached)
            db.rollback()
            out.append({"id": it["id"], "error": True, "reason": str(e)})
            if provider == "gemini":  # a failed call counts against the per-minute quota too
                time.sleep(max(0.0, GEMINI_GAP_S - (time.monotonic() - t0)))
            continue
        if provider == "gemini" and not r["cached"] and not r["abstained"]:
            time.sleep(max(0.0, GEMINI_GAP_S - (time.monotonic() - t0)))
        by_n = {x["n"]: x for x in r["passages"]}
        cited_papers = {by_n[c["n"]]["paper_id"] for c in r["citations"]}
        out.append({
            "id": it["id"], "error": False, "answer": r["answer"], "abstained": r["abstained"],
            "insufficient": r["abstained"] or refuses(r["answer"]),
            "citations": r["citations"], "invalid": r["invalid"],
            "cites_expected": bool(cited_papers & it["expected_ids"]),
            "cited": [f"[{c['n']}] {by_n[c['n']]['title']}: {by_n[c['n']]['text'][:300]}"
                      for c in r["citations"]],
            "model": r["model"],
        })  # fmt: skip
    return out


def _latency(
    db: Session, provider: str, model: str | None, questions: set[str], retrieval: bool
) -> list[int]:
    n_passages = func.jsonb_array_length(RagLog.retrieved)
    rows = db.execute(
        select(RagLog.question, RagLog.latency_ms)
        .where(RagLog.provider == provider, RagLog.model == model, ~RagLog.cached,
               RagLog.user_id.is_(None), RagLog.question.in_(questions),
               n_passages > 0 if retrieval else n_passages == 0)
        .order_by(RagLog.ts)
    ).all()  # fmt: skip
    latest = {q: ms for q, ms in rows}  # last real call per question
    return list(latest.values())


def _summary(name: str, items: list[dict], gen: list[dict], db: Session, retrieval: bool) -> dict:
    by_id = {it["id"]: it for it in items}
    ok = [g for g in gen if not g["error"]]
    answered = [g for g in ok if by_id[g["id"]]["answerable"] and not g["abstained"]]
    markers = sum(len(g["citations"]) + len(g["invalid"]) for g in ok)
    model = next((g["model"] for g in ok if g["model"]), None)
    lat = _latency(db, CONFIGS[name][0], model, {it["question"] for it in items}, retrieval)
    correct = [g["insufficient"] != by_id[g["id"]]["answerable"] for g in ok]
    return {
        "config": name,
        "model": model,
        "answered": len(ok),
        "errors": len(gen) - len(ok),
        "error_reasons": dict(Counter(g["reason"] for g in gen if g["error"])),
        "abstention_correct": mean(correct) if ok else None,
        "cites_expected": mean([g["cites_expected"] for g in answered])
        if retrieval and answered
        else None,
        "uncited_answers": mean([not g["citations"] for g in answered])
        if retrieval and answered
        else None,
        "citation_error_rate": sum(len(g["invalid"]) for g in ok) / markers if markers else 0.0,
        "latency_p50_ms": percentile(lat, 0.5) if lat else None,
        "latency_p95_ms": percentile(lat, 0.95) if lat else None,
    }


def _faithfulness(items: list[dict], gens: dict[str, list[dict]]) -> list[dict]:
    """Merge a fresh 20-answer sample into the CSV, keeping scores whose answer is unchanged."""
    path = datasets_dir() / "rag_faithfulness.csv"
    old = {(r["id"], r["config"]): r for r in csv.DictReader(path.open())} if path.exists() else {}
    by_id = {it["id"]: it for it in items}
    pool = [
        (name, g)
        for name in ("gemini", "ollama")
        for g in gens.get(name, [])
        if not g["error"] and by_id[g["id"]]["answerable"] and not g["abstained"]
    ]
    random.Random(SEED).shuffle(pool)
    rows = []
    for name, g in sorted(pool[:20], key=lambda x: (x[0], x[1]["id"])):
        prev = old.get((g["id"], name))
        keep = prev is not None and prev["answer"] == g["answer"]
        rows.append({
            "id": g["id"], "config": name, "question": by_id[g["id"]]["question"],
            "answer": g["answer"], "cited": " | ".join(g["cited"]),
            "faithfulness": prev["faithfulness"] if keep else "",
            "citations_total": len(g["citations"]),
            "citations_supported": prev["citations_supported"] if keep else "",
            "rater": prev["rater"] if keep else "",
        })  # fmt: skip
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, FAITH_FIELDS)
        w.writeheader()
        w.writerows(rows)
    return rows


def _manual(rows: list[dict], name: str) -> dict:
    scored = [r for r in rows if r["config"] == name and r["faithfulness"]]
    total = sum(int(r["citations_total"]) for r in scored if r["citations_supported"] != "")
    supported = sum(int(r["citations_supported"]) for r in scored if r["citations_supported"] != "")
    return {
        "faithfulness_mean": mean([int(r["faithfulness"]) for r in scored]) if scored else None,
        "citation_precision": supported / total if total else None,
        "rated": len(scored),
    }


def run(db: Session, store=None) -> dict:
    items = [json.loads(line) for line in (datasets_dir() / "rag_qa.jsonl").open()]
    for it in items:
        it["expected_ids"] = {str(x) for k in it["expected"] if (x := _canonical(db, k))}
    missing = [it["id"] for it in items if it["answerable"] and not it["expected_ids"]]

    # 1-2: retrieval and abstention (no LLM)
    for it in items:
        ps = rr.retrieve(db, it["question"], embeddings.embed([it["question"]])[0])
        it["top_sim"] = max((p.sim for p in ps), default=0.0)
        it["hit"] = bool({str(p.paper_id) for p in ps} & it["expected_ids"])
    dev = [it for it in items if it["split"] == "dev"]
    test = [it for it in items if it["split"] == "test"]
    tuned, dev_score = _tune(dev)
    recall = {
        s: mean(
            [it["hit"] for it in items if it["answerable"] and (s == "all" or it["split"] == s)]
        )
        for s in ("dev", "test", "all")
    }

    # 3: generation on test
    gens = {name: _generate(db, test, prov, ret) for name, (prov, ret) in CONFIGS.items()}
    summaries = [_summary(n, test, gens[n], db, CONFIGS[n][1]) for n in CONFIGS]

    # 4: manual sample
    faith = _faithfulness(test, gens)
    for s in summaries:
        s |= _manual(faith, s["config"]) if s["config"] in ("gemini", "ollama") else {}

    ab = _abstain_stats(test, tuned)
    table = [
        {
            "metric": "Retrieval Recall@6 (test / all)",
            "value": f"{recall['test']:.3f} / {recall['all']:.3f}",
        },
        {
            "metric": "Abstain threshold (dev-tuned cosine)",
            "value": f"{tuned:.2f} (production {rr.ABSTAIN_SIM:.2f})",
        },
        {"metric": "Abstention balanced acc. (test)", "value": f"{ab['balanced_accuracy']:.3f}"},
    ] + [
        {
            "metric": f"{s['config']}: answered / errors / abstention correct / cites expected / "
            "citation errors / faithfulness / citation precision / p50 ms",
            "value": " / ".join(
                _fmt(s.get(k))
                for k in (
                    "answered",
                    "errors",
                    "abstention_correct",
                    "cites_expected",
                    "citation_error_rate",
                    "faithfulness_mean",
                    "citation_precision",
                    "latency_p50_ms",
                )
            ),
        }
        for s in summaries
    ]
    return write(
        db,
        "rag",
        {
            "recall_at_6": recall,
            "abstain": {
                "tuned": tuned,
                "dev_balanced_accuracy": dev_score,
                "test": ab,
                "production": rr.ABSTAIN_SIM,
                "production_matches_tuned": abs(rr.ABSTAIN_SIM - tuned) < 1e-9,
            },
            "configs": summaries,
            "missing_expected": missing,
            "items": [{k: v for k, v in it.items() if k != "expected_ids"} for it in items],
            "generations": gens,
        },
        table,
    )


def _fmt(v) -> str:
    return "–" if v is None else f"{v:.3f}" if isinstance(v, float) else str(v)
