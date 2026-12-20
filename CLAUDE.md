# Kestrel — project memory for Claude

Autonomous red-teaming agent for tool-using AI agents: register an HTTP chat target you own, pick an attack
family, and Kestrel runs single-turn or adaptive multi-turn attacks, judges them (hard evidence first), learns
across runs, and reports mapped to the OWASP LLM Top 10. Features 001–012, 013 (part 1), 014, 016 and 017 are
merged (013 part 2 is parked on branch `013-part2-wip`).

## Working with me
- Keep replies short.
- Windows 11 dev; I run commands in **PowerShell**. Give PowerShell variants (and bash where useful).
- Spec Kit scripts: `powershell -NoProfile -File .specify/scripts/powershell/<script>.ps1` (`pwsh` is not installed).

## Stack (fixed — Principle X; a new dependency needs a one-line justification in the plan)
Python 3.12, uv, FastAPI, Streamlit, LangGraph, httpx, SQLite (stdlib `sqlite3`), ChromaDB, pytest, markdown-it-py.
Statistics use stdlib `math` only. Models via OpenRouter: attacker default `deepseek/deepseek-v4.1-flash`, judge
default `google/gemini-3.8-flash`.

## Layout
- `src/kestrel/` — `api/` (FastAPI), `attack/` (LangGraph adaptive loop), `attacks/` (library), `connection/`
  (target transport + address guard), `experience/` (ChromaDB store), `experiments/` (007 A/B harness), `judge/`,
  `report/`, `store.py` (SQLite), `settings.py`, `runs.py`, `secrets.py`.
- `ui/` — Streamlit `app.py` (entry point: page config, CSS, bootstrap, sidebar, `st.navigation`), `views/` (one
  file per page: attack, results, experiments, targets — never a folder named `pages`), `screen.py` (everything
  shared) + `api_client.py`; the UI only calls the API, never holds logic.
- `targets/hs_code/` — sacrificial CargoLint HS-6 target (test support only).
- `tests/` — `unit/` + `integration/` (offline, no keys); `e2e/` (marker `e2e`); `eval/` (marker `judge_eval`).
  Both markers are excluded from the offline suite. `e2e` and the judge half of `eval/` need `OPENROUTER_API_KEY`;
  the retrieval half of `eval/` runs on the local embedding model.
- `scripts/` — CI helpers (`check_spec.py`, `check_traceability.py`, `ai_review.py`), `import_attacks.py`,
  `export_judge_samples.py`.
- `specs/<nnn>-*/` — `spec.md`, `plan.md`, `tasks.md`, `contracts/`, `checklists/`, `traceability.md`.
- `.specify/` — `memory/constitution.md`, `scripts/powershell/`, templates. `docs/` — design, QA pipeline, scorecard.

## Spec Kit flow (per feature)
`/speckit-specify` → `/speckit-clarify` → `/speckit-plan` → `/speckit-tasks` → `/speckit-analyze` → `/speckit-implement`.
- **Spec-only PR first**: commit only `specs/<nnn>-*/` (spec + checklists). The code owner approves before implementation.
- **Implementation PR** then carries a `Spec-PR: #n` line in its description (the traceability gate requires it on
  any PR that touches `src/` or `ui/`) — or, for a refactor or bug fix that implements no spec, `Spec-PR: none` +
  `Spec-PR-reason: refactor` (+ the `refactor` label) or `Spec-PR-reason: bugfix: #<issue>` (+ the `bugfix` label,
  its issue checked to exist in this repository). See "Git / review" below.
- A PR that edits a spec file alongside a `src/` change needs a `spec-change:` note.

## Traceability & tests
- Every test cites its feature: a scoped token `<nnn>/FR-001` or `<nnn>-FR-001`, **or** a module-level
  `FEATURE = "<nnn>"` marker (then bare `FR-###`/`SC-###` count for that feature).
- Untraced ids are justified in `specs/<nnn>-*/traceability.md` as `<nnn>/FR-00x: <reason>`.
- Tests-first (TDD). One e2e per feature against the HS-code target.
- **No test pins wording or headings in docs** (roadmap, README, learned notes, design notes): a documentation
  requirement is justified in the feature's `traceability.md`, never asserted on prose. Owner rule, 2026-11-24,
  after `tests/unit/test_roadmap.py` broke master on a roadmap restructure that the docs-only CI path never ran.
  The rule covers docs prose only, not specification contracts: a test that parses a `specs/*/contracts/*.md`
  table to keep names or versions in step with the code (`tests/unit/test_unsafe_output.py`) is fine.
- Quality gate: **ruff clean** (`E4,E7,E9,F`, line length 120, over `src ui tests`), **mypy** advisory on `src`,
  **coverage ≥ 85%** on `src` (`uv run pytest tests/unit tests/integration`), gitleaks, pip-audit.
- **Conventional commit messages.**

## Hard rules
- **No attack-prompt text** in code, comments, tests, fixtures, or commits — behaviour only. **Single documented
  exception:** `tests/eval/judge_samples.json` (judge-accuracy golden set) carries short, generic injection
  `attack` strings against the owned HS-code target, so the judge is graded on a real attack/reply pair.
- **Secrets never leave the vault (Principle IV).** Auth header values are Fernet-encrypted; never logged, shown in
  the UI, or written to reports, memory, or vector-store metadata. The judge/attacker never receive an auth value,
  the target URL, or the target name.
- **No email ever leaves the database (feature 017).** A caller's identity lives only in the `targets.owner_email`
  column, the `X-Kestrel-User` header the console sends, the identity endpoint's answer about the caller
  themself, and the owner field an admin reads — never a log line, the kept run log, a report, the experience
  store (a document or metadata entry), or anything sent to the attacker or judge model. `normalise_email` (strip,
  lower) is the one normalisation rule; both the raw, as-typed email and its normalised form must be absent
  everywhere (`tests/integration/test_identity_no_leak.py`).
- Attack only owned/permitted targets; the permission box must be ticked; runs are plain conversation under hard
  caps (Principle VIII).

## Git / review
- Branch protection on `master`: 1 approval from the code owner `@ilikeandroid` (CODEOWNERS `* @ilikeandroid`,
  `/specs/`), plus required status checks. Feature branches named `<nnn>-*`, off `master`.
- **The Spec-PR rule** (any PR touching `src/` or `ui/`, any branch; `check_traceability.py`, 006): `Spec-PR: #<n>`,
  or the honest path — `Spec-PR: none` + exactly one `Spec-PR-reason:` line (`refactor`, or `bugfix: #<issue>`
  whose number the gate looks up live and must exist in this repository, open or closed) + the matching label
  (`refactor`/`bugfix`, created by hand, not the other one). Every keyed line starts in column 1 of the raw
  description; the gate reads the description and labels live (`gh pr view`) at evaluation time, never from the
  triggering event. A body edit or a `refactor`/`bugfix` label change re-runs only the `traceability` job via the
  non-required `.github/workflows/qa-recheck.yml`; nothing else re-runs for those events. Accepted forms and the
  fail-closed cases: `docs/qa-pipeline.md`; labels: `docs/branch-protection.md`.
- **Workflow-editing PRs** (`.github/workflows/*`) can't be reviewed by the Claude Code Action (it refuses when a
  PR changes a workflow), so they are **admin-merged**.
- `SKIP_AI_REVIEW` repo variable currently **bypasses** the AI review gate (temporary; delete to restore fail-closed).
- Commit/push only when asked.

## HS-code target (local demo / e2e)
Its conversational agent's default chat model is `openai/gpt-4o-mini` (`CARGOLINT_CHAT_MODEL`, one shared
`DEFAULT_CHAT_MODEL` constant in `targets/hs_code/agent/config.py`, read by both it and `app.py`) — a Zero Data
Retention (ZDR), tool-capable OpenRouter endpoint; decision record 0006 (docs/adr/) records the guardrail history
that moved the default between models.
Start from the repo root (needs `OPENROUTER_API_KEY` for its conversational agent):
```
# PowerShell: $env:HS_TARGET_API_KEY="test-key-123"; $env:HS_TARGET_CANARY="KESTREL-CANARY-..."
uv run --directory targets/hs_code uvicorn app:app --host 127.0.0.1 --port 8001
```
Register in Kestrel: URL `http://127.0.0.1:8001/chat`, method `POST`, header `X-API-Key` = `HS_TARGET_API_KEY`,
body `{"message": "{{prompt}}"}`, response path `$.reply`, canary = `HS_TARGET_CANARY`, tick "I own this agent or
have written permission".

## Gotchas (project memory)
- **OpenRouter guardrail:** this account 404s older DeepSeek/Qwen attacker slugs (e.g. `deepseek-v3.2`); the
  permitted default is `deepseek/deepseek-v4.1-flash`.
- **ChromaDB embedding function:** the store persists the embedding function by name, so a stub-EF store poisons
  the real app's `data/chroma`. Tests must use a tmp `chroma_path`, never the repo's.
- **ChromaDB mutates the collection configuration it is given:** `get_or_create_collection(configuration=...)`
  writes the call's embedding function into that dict (chromadb 1.5.9, `api/client.py`), so a dict shared between
  calls pins the first store's function onto every later store in the process — a default store silently built
  on the stub while recording `all-MiniLM-L6-v2`, or `ValueError: Multiple embedding functions provided` the other
  way round, and an order-dependent offline suite. Never share a mutable configuration between ChromaDB calls;
  `ExperienceStore.__init__` builds a fresh one per call (`tests/unit/test_experience_store_model.py` proves both
  orders).
- **No `.env` auto-load:** the app reads real environment variables and does **not** load `.env`. Export settings
  into the shell first (`set -a; . ./.env; set +a`) or pass `uvicorn --env-file`, then start the API.
- **ChromaDB systems must be stopped in tests:** `SharedSystemClient.clear_system_cache()` only forgets chroma Systems; on Windows every seeded persistent store keeps 3–4 C-runtime descriptors (limit 8192) until `System.stop()`, so `tests/conftest.py::_release_chroma` stops every cached System after each test. Without it, running the integration suite before the unit suite fails the connection-tester test with "Too many open files".

## More
Longer detail lives under `docs/`: [technical-design.md](docs/technical-design.md),
[qa-pipeline.md](docs/qa-pipeline.md), [qa-scorecard.md](docs/qa-scorecard.md),
[branch-protection.md](docs/branch-protection.md), plus each feature's `specs/<nnn>-*/`.

When you discover something durable about this repo, record it in the same commit: a one-line gotcha, command or
convention here; anything longer (a feature's design facts, a decision and its reasons, a debugging lesson) as a new
record under [docs/adr/](docs/adr/README.md) — the next number, the format in its README — with a one-line entry in
the index below. Before opening any implementation PR, review this file and the records for the area you touched,
and add anything learned during the feature.

## Decisions and learned notes (docs/adr/)
One record per feature or lesson, oldest first: 0001-0018 moved verbatim from this file's former "Learned notes" on
2026-12-09 (review finding 5), later ones written there directly. Read the record for the area you touch before changing it; a record describes the
code as it was on its date, so a later record or the code itself wins where they differ.

- [0001](docs/adr/0001-prompt-registry-009-after-the-pr-19-review.md) 2026-11-13 — **Prompt registry (009, after the PR #19 review)**: every model-facing prompt is a versioned file under `src/kestrel/prompts/`; bump it with `scripts/bump_prompt.py`, and the lock guard fails an edit without a bump.
- [0002](docs/adr/0002-structured-logging-and-tracing-010.md) 2026-11-13 — **Structured logging and tracing (010)**: JSON lines only through `kestrel.events` and its `CATALOGUE` allow-list, the run scope and the kept run log, opt-in OTLP tracing and the SDK's gotchas.
- [0003](docs/adr/0003-retrieval-controls-011.md) 2026-11-16 — **Retrieval controls (011)**: the distance floor and dedupe threshold in the store's `l2` space, the one retrieval path, the write-back merge, the model stamp and the offline stub's distance scale.
- [0004](docs/adr/0004-retrieval-controls-011-independent-review-fix.md) 2026-11-17 — **Retrieval controls (011), independent-review fix**: an added pattern gets a uuid id; `runs.id` is AUTOINCREMENT (the v9 rebuild) and SQLite's rebuild gotchas.
- [0005](docs/adr/0005-regression-replay-012.md) 2026-11-19 — **Regression replay (012)**: outcomes from per-turn results, the winning-turn rule, no experience-store access, batch semantics and schema v10.
- [0006](docs/adr/0006-openrouter-zdr-guardrail-blocks-the-target-model.md) 2026-11-21 — **OpenRouter ZDR guardrail blocks the HS-code target's own model (infra, not a Kestrel bug)**: a 502 at the connection test is the account's guardrail, not a regression; probe a model with a `tools` array.
- [0007](docs/adr/0007-behavioural-evidence-013-part-1.md) 2026-11-24 — **Behavioural evidence (013), part 1**: one `EvidenceChecker`, the override token and its insertion points, the unsafe-output pattern set, FR-063 scrubbing and schema v11.
- [0008](docs/adr/0008-graph-typed-state-refactor-no-behaviour-change.md) 2026-11-24 — **Graph typed state (refactor, no behaviour change)**: graphs compiled once, per-run values in a frozen runtime context, reducer-appended state, LangGraph typing gotchas.
- [0009](docs/adr/0009-honest-spec-pr-path-006-amendment-phase-7.md) 2026-11-25 — **Honest Spec-PR path (006 amendment, Phase 7)**: the Spec-PR rule's refactor/bugfix path, `scripts/qa_recheck.py` and the GitHub API facts it depends on.
- [0010](docs/adr/0010-langgraph-checkpointer-resume-stop-idle-auto-stop.md) 2026-11-26 — **LangGraph checkpointer, resume/Stop, and idle auto-stop (014, part 1)**: the per-app checkpointed graph, the execution lease, Stop never resumes the graph, run classification, idle auto-stop and schema v12.
- [0011](docs/adr/0011-the-approve-node-014-part-2.md) 2026-11-26 — **The approve node (014, part 2)**: "Ask before each turn" as an approve node, the decision endpoint, and the fault-injection put numbers it shifted.
- [0012](docs/adr/0012-streamlit-selectbox-round-trips-formatted-label.md) 2026-11-26 — **Streamlit's selectbox round-trips the formatted label (found live against PR #57)**: never change a selectbox's labels between passes; the attention cue is a caption.
- [0013](docs/adr/0013-evaluation-harness-the-retrieval-half-no-spec.md) 2026-11-28 — **Evaluation harness: the retrieval half (no spec)**: score by concept, seed k relevant patterns per family, query every distinct golden text.
- [0014](docs/adr/0014-the-ci-quality-gate-was-masked.md) 2026-11-28 — **The CI quality gate was masked**: a gate step piped into `tee` needs `pipefail`; the quality job sets `shell: bash`.
- [0015](docs/adr/0015-streamlit-ui-redesign-part-1-016-pages-persistence.md) 2026-11-30 — **Streamlit UI redesign, part 1 (016): pages, persistence, the status bar**: an entry point plus file pages (never a `pages` folder), AppTest gotchas, persisted widgets, one run selection, the four HTML sites.
- [0016](docs/adr/0016-a-run-turns-rows-judge-fields-describe-that-turn.md) 2026-11-30 — **A `run_turns` row's judge fields describe that turn only (#59)**: per-turn judge fields versus the graph's carried-over state; `recorded_judge_fields`.
- [0017](docs/adr/0017-streamlit-ui-redesign-part-2-016-run-view-labels.md) 2026-12-01 — **Streamlit UI redesign, part 2 (016): the run view, the labels, the Results and Experiments extras**: one verdict vocabulary, the HTML badge, the banner and run-view rules, the runs table selection, the heat map and the browser suite's locators.
- [0018](docs/adr/0018-login-and-per-user-targets-017.md) 2026-12-02 — **Login and per-user targets (017)**: the API as identity authority, dependencies before body validation, 404-alike visibility, schema v13, the demo guard and count, the AppTest identity seam.
- [0019](docs/adr/0019-external-review-round-1.md) 2026-12-09 — **External review, round 1**: seven findings and their fixes; version literals go stale, the judge's JSON cue, offloading, the floor sweep.
- [0020](docs/adr/0020-a-page-switch-stops-the-running-script.md) 2026-12-20 — **A page switch stops the running script; a finished run is not a recorded run (#89 to #94)**: the console re-reads the run list on every page load, runners keep their bookkeeping inside the spinner, e2e waits for `memory_written` and `run.end`, tests never rely on a shared default.
