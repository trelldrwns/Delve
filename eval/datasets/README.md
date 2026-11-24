# Evaluation datasets

## queries.jsonl (search, 50 queries: 20 dev / 30 test)

Built by `python -m delve.eval build-queries` (seed 42) from the seed corpus:

- A query is an OpenAlex topic; its `relevant` set is every canonical paper whose OpenAlex
  `primary_topic` is that topic (keys are `openalex:W…`, stable across reseeds).
- Topics with 6–40 papers in the corpus qualify; 50 are drawn round-robin across OpenAlex fields.
- `split` is fixed: weights are tuned on `dev` only, results are reported on `test`.

**Hand check (24-11-2026).** Each query was reviewed against a sample of three relevant titles.
Eight OpenAlex topic names did not describe their papers (for example "Diverse Legal and Medical
Studies" holds competition-law papers), so their query text was rewritten to what a member would
type (`REWRITE` in `delve/eval/queries.py`; the original name is kept in `topic_name`). The
relevance sets were not edited. Known bias: topic labels reward semantic matching over exact
terms.
