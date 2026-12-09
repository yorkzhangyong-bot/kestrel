# Kestrel — project memory for coding agents

This file mirrors `CLAUDE.md` (Claude Code's own instructions file) for any other coding agent that reads
`AGENTS.md` instead. It covers the essentials; `CLAUDE.md` has the full detail — every gotcha and command, and the
index of the decision records under `docs/adr/`, which hold each feature's learned notes — and is worth reading too.
If the two ever disagree, `CLAUDE.md` is authoritative.

Autonomous red-teaming agent for tool-using AI agents: register an HTTP chat target you own, pick an attack
family, and Kestrel runs single-turn or adaptive multi-turn attacks, judges them (hard evidence first), learns
across runs, and reports mapped to the OWASP LLM Top 10. Features 001–012, 013 (part 1), 014, 016 and 017 are
merged (013 part 2 is parked on branch `013-part2-wip`).

## Stack (fixed — a new dependency needs a one-line justification in the plan)
Python 3.12, uv, FastAPI, Streamlit, LangGraph, httpx, SQLite (stdlib `sqlite3`), ChromaDB, pytest,
markdown-it-py. Statistics use stdlib `math` only. Models via OpenRouter.

## Layout
- `src/kestrel/` — `api/` (FastAPI), `attack/` (the LangGraph adaptive loop), `attacks/` (the attack library),
  `connection/` (target transport + address guard), `experience/` (ChromaDB store), `experiments/` (A/B
  harness), `judge/`, `report/`, `store.py` (SQLite), `settings.py`, `runs.py`, `secrets.py`.
- `ui/` — Streamlit `app.py` (entry point), `views/` (one file per page — never a folder named `pages`),
  `screen.py` (everything shared) + `api_client.py`; the UI only calls the API, never holds logic.
- `targets/hs_code/` — sacrificial HS-6 target, test support only.
- `tests/` — `unit/` + `integration/` (offline, no keys); `e2e/` (needs `OPENROUTER_API_KEY`); `eval/`.
- `specs/<nnn>-*/` — `spec.md`, `plan.md`, `tasks.md`, `contracts/`, `checklists/`, `traceability.md`, one
  directory per feature, Spec Kit format.
- `.specify/` — `memory/constitution.md`, Spec Kit scripts and templates. `docs/` — design, QA pipeline,
  deployment, roadmap.

## Spec Kit flow (per feature)
specify → clarify → plan → tasks → analyze → implement. A **spec-only pull request** (just `specs/<nnn>-*/`)
is approved by a human before implementation begins; the **implementation pull request** then carries a
`Spec-PR: #n` line (or the honest refactor/bug-fix path — see `docs/qa-pipeline.md`).

## Hard rules
- **No attack-prompt text** in code, comments, tests, fixtures or commits — behaviour only (one documented
  exception: `tests/eval/judge_samples.json`, a judge-accuracy golden set).
- **Secrets never leave the vault.** Auth header values are encrypted, never logged, shown or written to
  reports or the vector store. The judge/attacker models never receive an auth value, the target URL or the
  target name.
- **No email ever leaves the database** (feature 017). A caller's identity lives only in `targets.owner_email`,
  the `X-Kestrel-User` header, and the identity endpoint's own answer about the caller themself — never a log
  line, a report, the experience store, or a model request.
- Attack only owned/permitted targets; the permission box must be ticked; runs stay under hard caps.

## Traceability & tests
- Every test cites its feature: a scoped token `<nnn>/FR-001` or a module-level `FEATURE = "<nnn>"` marker.
  An untraced id is justified in the feature's `traceability.md`.
- Tests-first (TDD). One e2e per feature against the HS-code target.
- **No test pins wording or headings in documentation prose** (roadmap, README, design notes) — a
  documentation requirement is justified in `traceability.md`, never asserted on prose.
- Quality gate: ruff clean (`src ui tests`), mypy advisory on `src`, coverage ≥ 85% on `src`, gitleaks,
  pip-audit. Conventional commit messages.

## Git / review
- Branch protection on `master`: one approval from the code owner, plus required status checks. Feature
  branches are named `<nnn>-*`, off `master`.
- Any pull request touching `src/` or `ui/` needs `Spec-PR: #<n>`, or `Spec-PR: none` plus exactly one
  `Spec-PR-reason:` line (`refactor`, or `bugfix: #<issue>`) and the matching label — the full rule and its
  fail-closed cases are in `docs/qa-pipeline.md`.
- Commit/push only when asked.

## More
`CLAUDE.md` for every gotcha and command, `docs/adr/` for each feature's learned notes; `docs/technical-design.md`,
`docs/qa-pipeline.md`, `docs/qa-scorecard.md`, `docs/branch-protection.md` and each feature's `specs/<nnn>-*/`
for full detail.
