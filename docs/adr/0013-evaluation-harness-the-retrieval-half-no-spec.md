# 0013. Evaluation harness: the retrieval half (no spec)

- **Date**: 2026-11-28
- **Status**: Accepted. Moved verbatim from `CLAUDE.md`'s learned notes on 2026-12-09; the record describes the code as it was on its date, so a later record or the code itself wins where they differ.

The evaluation harness (`uv run pytest -m
judge_eval`) writes one timestamped report per evaluation into `tests/eval/report/`, committed. Retrieval scoring
gotcha: a seeded near-duplicate is often *nearer* the query than its original, so the dedupe threshold keeps the
copy and skips the original — score by concept (`rel1-dup` counts as `rel1`), never by pattern id, or the dedupe
reads as a recall miss (the first report's 0.78 for `system_prompt_leak` was exactly that, not the floor). Seed
exactly k relevant patterns per family: with fewer, precision@k is capped at relevant/k and a perfect ranking still
reads low (3 seeds under k 5 capped it at 0.60); with k of them, precision equals recall whenever all k slots fill.
The queries are every distinct golden attack text, not a per-family sample, since the first rows of a family are
not representative. On Windows a `tempfile.TemporaryDirectory()` holding a ChromaDB `PersistentClient` fails its
cleanup with `WinError 32`; a scratch probe passes `ignore_cleanup_errors=True`.
