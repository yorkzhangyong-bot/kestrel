# Evaluation reports

Each run of the evaluation tool (`uv run pytest -m judge_eval`) writes one timestamped markdown report per
evaluation:

- `judge-eval-<YYYYmmdd-HHMMSS>.md` — the judge-accuracy evaluation against the golden set
  (`tests/eval/judge_samples.json`), named per judge prompt version, with the per-family confusion, the
  production-faithful recall gate (0.80), and every row's label and verdict.
- `retrieval-eval-<YYYYmmdd-HHMMSS>.md` — the retrieval (RAG) evaluation over the seeded temporary store (20
  patterns per family: five relevant ones and distractors), queried with every distinct golden attack text:
  recall@k, precision@k, mean distances and the floor/dedupe drops per family, then every query's hints and missed
  relevant patterns; a sweep of distance floors and k with the floor the rule recommends; the seedless queries of
  011 research D6 on a fresh store of the shipped seeds; and how far the everyday patterns sit from the queries.

Reports are committed deliberately: they are the measurement history. They carry numbers, ids and versions only —
never attack or reply text (CLAUDE.md's hard rules).
