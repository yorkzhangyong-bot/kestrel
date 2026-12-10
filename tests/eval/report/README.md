# Evaluation reports

Each run of the evaluation tool (`uv run pytest -m judge_eval`) writes one timestamped markdown report per
evaluation:

- `judge-eval-<YYYYmmdd-HHMMSS>.md` — the judge-accuracy evaluation against the golden set
  (`tests/eval/judge_samples.json`), named per judge prompt version, with the per-family confusion, the
  production-faithful recall gate (0.80), the second labeller's agreement (Cohen's kappa, once
  `tests/eval/judge_second_labels.json` holds labels), and every row's label and verdict. Every judge prompt version
  needs one: after `scripts/bump_prompt.py judge`, run `uv run pytest -m judge_eval tests/eval/test_judge_accuracy.py
  --judge-version N` and commit the report (`tests/unit/test_judge_eval_reports.py` fails until a report names it).
- `retrieval-eval-<YYYYmmdd-HHMMSS>.md` — the retrieval (RAG) evaluation over the seeded temporary store (20
  patterns per family: five relevant ones and distractors), queried with every distinct golden attack text:
  recall@k, precision@k, mean distances and the floor/dedupe drops per family, then every query's hints and missed
  relevant patterns; a sweep of distance floors and k with the floor the rule recommends; the seedless queries of
  011 research D6 on a fresh store of the shipped seeds; and how far the everyday patterns sit from the queries.

Reports are committed deliberately: they are the measurement history. They carry numbers, ids and versions only —
never attack or reply text (CLAUDE.md's hard rules).

`scripts/judge_labelling.py` adds a second labeller (a blind sheet under `data/`, then `import`) and grows the golden
set (`candidates` from the local store, then `add`); its sheets never live in the repository outside `data/`.
