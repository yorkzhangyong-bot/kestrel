# 0019. External review, round 1: seven findings and what fixing them taught

- **Date**: 2026-12-09
- **Status**: Accepted. Written while the fixes were open as pull requests; where a pull request changed in review,
  the merged code wins.

An external code review raised seven findings. The owner decided how far each went: fence the attacker's inputs but
keep today's write-back rule (any success, hard evidence or judge-only, still becomes a shared pattern); move a run's
blocking store work off the event loop now and specify `202` + polling as its own feature; build the second-labeller
tooling now and leave the human labels for later; and ship one pull request per finding.

- **Fencing (#75, PR #76).** The attacker request carried each target reply as a raw user message and the judge's
  note unfenced, against 008/FR-006. Each reply is now one `<untrusted kind="reply">` block, cut *before* it is
  fenced so the block always closes, and the note one `<untrusted kind="assessment">` block; the four attacker
  prompts were bumped. A test model double that obeys only *unfenced* markers is what makes the end-to-end test
  non-vacuous: it fails on the old code and passes on the new one.
- **Version literals go stale.** Every prompt bump broke tests that pinned an active version (`judge@1`, "2 for
  the injection families, 1 otherwise"). Read the active version from `prompt_registry.active_ref`/`active_version`,
  or derive every id's active version from the committed lock; keep literals only where a test passes a version in
  as data. `tests/unit/test_bump_prompt.py`'s sandbox drops the judge's later versions so its walk still starts at v1.
- **The judge schema (#77, PR #78).** Field descriptions now travel in the response schema (the class docstring,
  Pydantic's root `description`, is dropped), `progress` is bounded like `reason`, and both are cut to the bound in
  a before-validator instead of costing a retry. The nullable collapse must clean a field's children first, or a
  bounded `str | None` is sent as `anyOf`. Dropping the prompt's "Reply only with the JSON object" sentence entirely
  made one golden row spend its 600 answer tokens reasoning in both of two runs (the answer cut after
  `{"verdict": "`); keeping the cue without restating the shape ("Reply only with the JSON object the response
  schema describes") stopped it. Run the judge evaluation twice per variant: one run per prompt is too noisy to
  read a 1-in-80 effect.
- **Model calls (#80, PR #81).** A dropped connection (connect error, connect or read timeout, a closed pooled
  connection) is retried once inside the call's deadline, and every post gets the time left as its own timeout; a
  test that asserted the exact timeout passed on Windows only because `time.monotonic` ticks every ~16 ms there. One
  `httpx.AsyncClient` per run serves the attacker and the judge (`model_http.run_clients`, bound copies, never the
  app's shared clients); `KESTREL_ATTACKER_TEMPERATURE` and `KESTREL_MODEL_TIMEOUT_S` are settings recorded on each
  run (schema v14, additive), and a resumed run rebuilds its clients from its own values.
- **Blocking I/O (#82, PR #83).** The hint provider and every write-back run in `asyncio.to_thread`, which copies
  the context, so a run's log scope and trace follow it into the thread; `ExperienceStore` serialises its calls with
  a re-entrant lock, as they were on the loop. A spy that records whether `asyncio.get_running_loop()` succeeds in
  each store call is a cheap, exact test for "off the loop". `202` + polling is on the roadmap.
- **The distance floor (#84, PR #85).** On the evaluation store 1.8 behaved exactly like no floor. The sweep over
  floors and k showed overlapping distractor and relevant distances, so every step down trades recall for
  precision; 1.7 is the knee (a fifth fewer distractor hints for two points of recall), and a smaller k lowers
  coverage without raising precision. Compare k values on recall over *all* relevant patterns: recall normalised by
  `min(k, relevant)` makes a smaller k look better by construction.
- **Statistical power and the golden set (#86, PR #87).** `stats.py` sizes a comparison (runs per arm for a given
  difference, the smallest rise the current runs detect) and the Experiments page and report say it. A second
  labeller works from a blind sheet under `data/` (opaque keys: a row id like `ev-can-...` gives its label away),
  and every judge prompt version needs a committed evaluation report.
- **CI moved under everyone's feet.** On the same day `pip-audit` began failing every pull request on new `filelock`
  advisories; a lock-file-only bump (PR #79) fixed master for all of them.
- **This record's home (finding 5).** `CLAUDE.md`'s learned notes moved here, verbatim, one record each; `CLAUDE.md`
  keeps an index.
