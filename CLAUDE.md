# CLAUDE.md: Delve

You are building **Delve**, the Chanakya University research commons (Data Mining and Warehousing mini-project, due **28-11-2026**).

## Always read first
1. `MAIN_PROMPT.md`: what to build, the stack, the data model, feature specs, the evaluation plan, and the **phase plan**.
2. `DESIGN.md`: tokens, motion, the floating dock and search spec, screens, components.
3. `PROGRESS.md`: the current phase, checkboxes, the decisions log, open questions.

## How to work
- Work **one phase at a time**, in order. At the end of a phase:
  - run `make test`
  - update `PROGRESS.md`
  - commit as `phase N: <summary>`
  - then **stop** and give the user a short checklist: what to run, what to click, what they should see

  Continue only when the user says so.
- Keep commits small and frequent within a phase.
- Locked decisions (MAIN_PROMPT §3 and the PROGRESS decisions log) don't change without asking. Log any new non-trivial technical choice in the decisions log.
- If you are behind schedule, use the cut list in MAIN_PROMPT §13, and tell the user what you cut.
- Add every new library or model to `docs/report/libraries.md`: what it does here, and why it was chosen.

## Hard rules
- **Never commit secrets.** Config lives in `.env`, which is gitignored. `.env.example` holds placeholders only.
- Raw external responses go to the MinIO `bronze` bucket **unchanged**, before any parsing.
- Synthetic rows use the same tables as real data, with `is_synthetic = true`. No schema forks.
- Private notes, collections and posts are **never** sent to a hosted LLM.
- The app must run fully offline: no Gemini key, Ollama or extractive fallback, seed corpus loaded from the snapshot.
- Front end: no raw hex values in components. Use the tokens from `src/design/`. Respect `prefers-reduced-motion`.
- Fixed seeds everywhere. `make eval` must regenerate every number in the report.

## Commands
`make up` · `make dev` · `make migrate` · `make seed` · `make synth` · `make jobs` · `make eval` · `make test` · `make reset-demo`
