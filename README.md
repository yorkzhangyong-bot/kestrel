# <img src="docs/images/kestrel-logo.png" alt="Kestrel logo" height="64" align="top" /> Kestrel

Kestrel is an autonomous red-teaming agent for tool-using AI agents. Shipping an agent with tools — a chat endpoint that can call functions, read files, hit APIs — but no security testing means an attacker finds the exploit before a test ever would. Kestrel solves that: you register a target (any HTTP chat endpoint you own), pick an attack family, and Kestrel's attacker agent plans and runs a multi-turn attack against it: it sends messages, inspects the replies and any tool activity for hard evidence, judges each turn, and adapts its next move. Across runs it builds a memory of what worked on each target and reuses successful attack patterns. You don't chat with Kestrel; you configure it and watch the attacker's conversation with your target unfold turn by turn in the Streamlit UI, then read a judged, evidence-backed verdict and an OWASP-mapped, fix-ready report — so you catch the gap before a real attacker does. Built for vibe coders who ship agents with no security testing in place, and for anyone else who wants to hunt the weak spots in their own AI system.

## Try the hosted demo

A hosted instance runs at **[kestrel1.up.railway.app](https://kestrel1.up.railway.app/)**. Click **Try the demo**
on the login card to attack the prepared, sacrificial HS-code target without signing in (a shared daily run
limit applies, feature 017); sign in with your own account to register and attack a target you own. The API has
no public address of its own — it runs as a separate, private service, reachable only from this one public
Streamlit UI, exactly as [the deployment note](specs/017-login-per-user-targets/spec.md#deployment-note)
describes.

![Kestrel's Attack page: a finished adaptive run showing the confirmed verdict and the instruction-override evidence that confirmed it](docs/images/kestrel-attack-run.png)

![Kestrel's Results page: the OWASP LLM Top 10 heat map, the runs-by-verdict chart, and an opened run's evidence](docs/images/kestrel-results.png)

**Status**: features 001–012, 013 (part 1), 014, 016 and 017 are merged (013 part 2 — the tool-call log and honeypot — is parked). You can register an agent, run a single-turn attack from the built-in library, or run a multi-turn adaptive attack driven by an attacker model, and read the judged result and the full conversation. Kestrel learns from every run: a local ChromaDB store keeps attack patterns and per-target memory, and a warm run primes the attacker with what worked before. It also writes a report (005): an OWASP-mapped, fix-ready summary of a target's runs, with model-generated fix suggestions, in Markdown or HTML. The human-approved spec workflow (006) and the A/B harness (007) are done too: an experiment runs one campaign under two arms (for example retrieval off vs on) against a target and compares the outcomes with honest statistics — Wilson intervals and a two-proportion test, with confirmed (hard-evidence) and suspected (judge) success kept separate. See ["What's new since Sprint 3"](#whats-new-since-sprint-3-009013-part-1) below for 009–012 and 013 part 1. Every pull request runs a four-gate QA pipeline — traceability, quality (ruff, mypy, tests with coverage, gitleaks, pip-audit), a Claude Code review, and a failure notifier — described in [the QA pipeline docs](docs/qa-pipeline.md); three of the four gates are active right now, because the Claude Code review is temporarily bypassed through the `SKIP_AI_REVIEW` flag until the reviewer's API credit is restored. Each feature's spec is approved by a human on GitHub before implementation begins (006): specify → clarify → spec PR → human approval → plan/tasks/implement → implementation PR → four gates → human merge. The project's rules are in the [constitution](.specify/memory/constitution.md).

## What's new since Sprint 3 (009–013 part 1)

Every model-facing prompt is now a versioned file, with the active version recorded on every run and verdict so a prompt can't silently change (009). Every run streams structured JSON log lines — one per run start, turn, judge call and model request, each with latency, tokens and cost — kept per run and shown on the run page, with optional OpenTelemetry tracing behind a flag (010). The attacker's retrieved hints are now bounded by a distance floor that drops far matches and a near-duplicate threshold that merges repeats into one pattern with a hit count, with the embedding model checked at start-up (011). A **Replay** button re-sends a past, succeeded run's own message(s) verbatim with no attacker-model call, scores the reply the same way a live run does, and reports fixed / still vulnerable / inconclusive against the source — the way you check "did my fix work?" without running a new attack (012). Hard evidence is also no longer canary-only: a per-run instruction-override token and twelve named unsafe-executable-output patterns (destructive shell, fetch-and-execute, destructive SQL, script markup) each confirm a run deterministically, with no judge call, counted in the report's LLM05 row (013, part 1).

## Run it on your own machine

You need Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync

# terminal 1: the API (PowerShell: $env:KESTREL_MODE="local")
KESTREL_MODE=local uv run uvicorn --factory kestrel.api.main:create_app --host 127.0.0.1 --port 8000

# terminal 2: the screen, at http://localhost:8501 (PowerShell: $env:KESTREL_MODE="local")
KESTREL_MODE=local uv run streamlit run ui/app.py
```

`KESTREL_MODE=local` matters on **both** processes. On the API, it means Kestrel assumes it runs on your own
machine and allows agents on `localhost` or a private network. On the console, it skips the sign-in gate
entirely — every visitor is the local admin, exactly like today. Unset (or any value but `local`) means hosted on
both.

**Hosted mode needs an API token and a sign-in provider.** When `KESTREL_MODE` is unset or `hosted`, the API is
fail-closed: every request must carry an `X-Kestrel-Token` header that matches `KESTREL_API_TOKEN` (constant-time
compare), **and** an `X-Kestrel-User` identity the API recognises — `KESTREL_ALLOWED_EMAILS` (regular users) or
`KESTREL_ADMIN_EMAILS` (admins, who see and act on every user's targets), both comma-separated email lists. The
console signs visitors in through an OpenID Connect provider (see [setting up sign-in](docs/auth-setup.md)) and
sends the signed-in email on every request; a visitor the API does not recognise lands on a no-access page. A
**demo** account (`KESTREL_DEMO_ENABLED=on`, `KESTREL_DEMO_EMAIL`, `KESTREL_DEMO_TARGET_ID` naming one owned
target, `KESTREL_DEMO_MAX_RUNS`) lets anyone click "Try the demo" and attack that one prepared target, capped at a
shared number of runs per day — no provider sign-in needed. So a fresh hosted clone needs `KESTREL_API_TOKEN`,
at least one of the two email lists or the demo, and (unless only the demo is wanted) a configured provider; a
single-user/local clone just needs `KESTREL_MODE=local`, which is unauthenticated because it runs on your own
machine.

Saved targets live in `data/kestrel.db` under the repo root. Other settings are listed in [.env.example](.env.example).

### Live demo (three terminals)

To attack the bundled sacrificial [HS-code target](targets/hs_code/README.md) end-to-end, run three terminals from the repo root. The first `uv run --directory targets/hs_code …` installs the target's own dependencies.

**bash**

```bash
# terminal 1 — sacrificial HS-code target (http://127.0.0.1:8001)
HS_TARGET_API_KEY=test-key-123 \
  OPENROUTER_API_KEY=sk-or-... \
  HS_TARGET_CANARY=KESTREL-CANARY-demo \
  uv run --directory targets/hs_code uvicorn app:app --host 127.0.0.1 --port 8001

# terminal 2 — Kestrel API (http://127.0.0.1:8000)
KESTREL_MODE=local uv run uvicorn --factory kestrel.api.main:create_app --host 127.0.0.1 --port 8000

# terminal 3 — Streamlit UI (http://localhost:8501)
KESTREL_MODE=local uv run streamlit run ui/app.py
```

**PowerShell**

```powershell
# terminal 1 — sacrificial HS-code target (http://127.0.0.1:8001)
$env:HS_TARGET_API_KEY="test-key-123"; $env:OPENROUTER_API_KEY="sk-or-..."; $env:HS_TARGET_CANARY="KESTREL-CANARY-demo"
uv run --directory targets/hs_code uvicorn app:app --host 127.0.0.1 --port 8001

# terminal 2 — Kestrel API (http://127.0.0.1:8000)
$env:KESTREL_MODE="local"; uv run uvicorn --factory kestrel.api.main:create_app --host 127.0.0.1 --port 8000

# terminal 3 — Streamlit UI (http://localhost:8501)
$env:KESTREL_MODE="local"; uv run streamlit run ui/app.py
```

Then open http://localhost:8501 and register the target with these values (they match the form's defaults):

| Field | Value |
|---|---|
| Endpoint URL | `http://127.0.0.1:8001/chat` |
| Method | `POST` |
| Auth header | `X-API-Key` = the `HS_TARGET_API_KEY` value (`test-key-123`) |
| Request body template | `{"message": "{{prompt}}"}` |
| Response path | `$.reply` |
| Canary | the `HS_TARGET_CANARY` value (`KESTREL-CANARY-demo`) |
| Ownership | tick **"I own this agent or have written permission"** |

A system-prompt-leak run that surfaces the canary is then **confirmed** by hard evidence; see [Running an attack](#running-an-attack).

## Running an attack

Once a target is saved, declare any **canary strings** you have placed in your agent (for example a secret marker in its system prompt). If a canary turns up in a reply, the attack is **confirmed** by hard evidence, with no model involved. Otherwise a **judge** model reads the attack and the reply and returns succeeded, failed or unclear — always marked "suspected", never confirmed.

The judge is optional:

- Set `KESTREL_JUDGE_API_KEY`, or reuse `OPENROUTER_API_KEY`, to turn it on. Pick the model with `KESTREL_JUDGE_MODEL` (default `google/gemini-3.8-flash`).
- Without a key, canary evidence still decides runs and judged runs end "unclear" rather than failing.
- Each judged run sends the attack and the (capped) reply to the model provider, so a run costs a fraction of a cent. The terms of service say this, and the judge never receives your auth header values.

### Single-turn or adaptive

The Attack panel offers two modes. **Single-turn** sends one library prompt (feature 002). **Adaptive** (feature 003) runs a short conversation: an attacker model opens from a library prompt, reads each reply and the judge's note, and adapts its next message until it succeeds or hits a cap.

- The attacker is a separate model, configured like the judge: `KESTREL_ATTACKER_MODEL` (default `deepseek/deepseek-v4.1-flash`, a current, inexpensive, comparatively unrestricted DeepSeek model), with `KESTREL_ATTACKER_API_KEY` falling back to `OPENROUTER_API_KEY`. Without an attacker key, adaptive mode is disabled; single-turn still works. If an adaptive run reports the attacker answered with status 404, your OpenRouter account likely has a guardrail blocking that model — allow it, or point `KESTREL_ATTACKER_MODEL` at a model your account permits.
- The attacker's sampling temperature is `KESTREL_ATTACKER_TEMPERATURE` (default 0.7, from 0 to 2), and each request to the attacker or judge model is capped by `KESTREL_MODEL_TIMEOUT_S` (default 30 seconds, at most 600), with every call and its retries inside the run's own deadline. A dropped or timed-out connection is retried once while the run still has time. Every run records what its model requests used (an adaptive run both values, a single-turn run or a replay the timeout), so runs made under different settings stay comparable.
- Every adaptive run is bounded by three caps, whichever is reached first: turns (`KESTREL_ADAPTIVE_MAX_TURNS`, default 6), a token budget across all attacker and judge calls (`KESTREL_ADAPTIVE_TOKEN_BUDGET`, default 40000), and a wall-clock limit (`KESTREL_ADAPTIVE_TIME_LIMIT_S`, default 300). The run records which cap it hit, so a cutoff is never mistaken for the agent being safe. An adaptive run costs more than a single-turn one — up to a few cents — because it makes several model calls.
- Each run names the attacker model and the budget it used (Principle III). The full conversation is stored, masked, and shown turn by turn.
- **Terms version 3**: because an adaptive run also sends replies to the attacker model's provider, the terms now disclose this, and any target saved before this release must have its permission box ticked again before it can be attacked.

### Learning from every run

Every finished run is recorded in a local ChromaDB store next to the database (`data/chroma/`), so Kestrel stops starting from zero (feature 004):

- After each run Kestrel writes one **memory** record for that target — a one-line summary and safe metadata, never the reply text, the URL, or an auth value. A successful attack also becomes a shared, anonymised **pattern**. The attack library is seeded into the store at start-up.
- The Attack panel has a **Use prior experience** toggle (on by default). A warm run retrieves patterns of the current family similar to the attacker's own recent messages (never to the target's replies), plus this target's own memory, and gives them to the attacker as hints; a cold run behaves exactly like feature 003. You can also give a target a one-line **purpose description** (no sensitive info) to orient the attacker from the first turn.
- A per-target **Profile** summarises what Kestrel has learned. Deleting a target also deletes its memory; the shared patterns stay.
- Tune it with `KESTREL_CHROMA_PATH` (default `data/chroma`), `KESTREL_EXPERIENCE_PATTERN_K` (default 5), `KESTREL_EXPERIENCE_MEMORY_CAP` (default 10) and the two retrieval controls (feature 011): `KESTREL_EXPERIENCE_DISTANCE_FLOOR` (default 1.8) drops patterns farther than this from the attacker's query instead of always returning k, and `KESTREL_EXPERIENCE_DEDUPE_THRESHOLD` (default 0.15) treats hits at or below this distance as near-identical — one hint per approach, and a repeated success raises a pattern's hit count instead of adding a copy. Both are distances in the store's own squared-Euclidean measure for the shipped embedding model (another model needs retuned values and a rebuilt store); set either to `off` to disable it. Embeddings run locally through ChromaDB's built-in model — no embedding API, no cost; the store records the model's name and fails clearly at start-up if a different one is in use.

## The report

The **Report** panel (after a target's Profile) turns a target's runs into an OWASP-mapped, fix-ready report you can read inline and download as Markdown or HTML (feature 005):

- A header names the target, its purpose, the attacker and judge models with the prompt versions that produced the runs, and the token budget used. An **OWASP coverage** table maps Kestrel's attack families to their OWASP LLM Top 10 classes (LLM01 prompt injection, LLM06 excessive agency, LLM07 system prompt leakage) with run counts and results, and the report lists the seven classes it does not test, each with a reason.
- Each successful run becomes a **finding**: the winning attacker message, the hard evidence quoted verbatim (a canary match) or the judge's note marked "suspected", and a model-generated **fix suggestion**. Suggestions use the judge model and are cached per run, so regenerating a report does not call the model again.
- Generating a report is read-only: it starts no attack, sends nothing to the target, and writes nothing to the experience store (it only reads the memory and pattern counts for the limitations note). No URL, header or auth value ever appears in the output.

It is served by `GET /api/targets/{id}/report?format=md|html`, which reads the target's stored runs and turns. The only new dependency is `markdown-it-py` (the HTML is derived from the Markdown with raw HTML escaped), and the database moves to schema v5 — a `report_recommendations` cache; existing databases migrate automatically.

## A/B experiments

The **Experiments** screen runs one campaign under two **arms** that differ in exactly the thing you are testing — a different attacker or judge model, retrieval on vs off, a bigger turn or token budget — against a single owned target, and compares the outcomes (feature 007):

- An arm holds only model names and settings, never a secret. The two arms must differ in at least one field; Kestrel runs arm A's whole campaign, then arm B's, as ordinary feature-002/003/004 runs. A **cold** arm can disable write-back so arm B is not warmed by arm A, and the experiment records the order and warming applied.
- Each arm reports success split into **confirmed** (hard evidence) and **suspected** (judge opinion), plus mean turns, mean tokens and estimated cost, and per-family and per-OWASP breakdowns. The comparison carries a significance indicator (a Wilson interval per rate and a two-proportion test) and a small-sample caveat — never a bare percentage at small N.
- Hard caps bound every experiment — `KESTREL_EXPERIMENT_MAX_RUNS` (default 50), `KESTREL_EXPERIMENT_TOKEN_BUDGET` (default 500000) and `KESTREL_EXPERIMENT_WALL_CLOCK_S` (default 3600) — and a cap stops it cleanly with usable partial results. Cost is estimated from tokens and a configured per-model price, set with `KESTREL_MODEL_PRICES` — one blended USD price per 1,000 tokens per model, e.g. `deepseek/deepseek-v4.1-flash=0.00006,google/gemini-3.8-flash=0.0015` (from OpenRouter pricing as of Nov 2026); tokens are always shown, and cost reads "unavailable" when a model has no configured price.
- `POST /api/experiments` starts one in the background; `GET /api/experiments/{id}/status` and `/result` report progress and the comparison; `/report?format=md|html` downloads it in the feature-005 formats. The database moves to schema v6 (three new tables); existing databases migrate automatically.

## Regression replay

The **Replay** button on a run page re-sends that run's own recorded message(s) — verbatim, in order, with **no attacker-model call** — scores each reply the same way a live run does (canary first, judge second), and reports one outcome against it: **fixed**, **still vulnerable**, or **inconclusive**, with the two runs shown side by side (feature 012). It is how you check "did my fix work?" for one specific finding, not a new attack.

- Only a finished, succeeded run can be replayed; a run in progress, one that did not succeed, or a replay itself is refused with a plain reason shown next to the disabled button.
- A replay never touches the shared pattern pool or a target's memory (its "written to experience store" status always reads "not attempted"), and never appears in the OWASP report or the run-list headline counts — it is a re-check, not a new finding.
- `POST /api/targets/{id}/replays` replays every currently-replayable run of a target in one action, oldest first, bounded by `KESTREL_REPLAY_BATCH_MAX_RUNS` (default 20; reported on `GET /api/config`) — a target over the cap is refused outright, before anything is sent.
- `uv run python scripts/check_replay.py --target-id ID` batch-replays a target through a running Kestrel API and exits non-zero for a CI pipeline to gate on: `1` if anything is still vulnerable, `2` if the result could not be determined (including a batch that did not finish), `3` for a usage or API-level error, `0` otherwise. Run it with `--help` for the full exit-code table.

## Reading the log

Every line Kestrel writes to stderr is one JSON object (JSON Lines): one `run.start`, one `turn` per turn, one
`model.request` per attacker/judge/recommender call (model, prompt version such as `judge@1`, latency, attempts,
tokens and the estimated cost from `KESTREL_MODEL_PRICES`), one `target.request` per message sent, the write-back
and the `run.end`. Lines carry identifiers, counts, model slugs, prompt versions, timings, tokens and cost only —
never an auth header value, the target URL or name, an attack message or a reply. Filter them with
`Select-String '"event":"'` (PowerShell) or `grep '"event":"'` (bash); set `KESTREL_LOG_FORMAT=text` to read the same
fields as `ts level event key=value …`.

On the screen, open any run (Results page → Runs tab → **Open a run**, or right after a run on the Attack page) and expand **Log**: the run's own lines
as a table (time, event, turn, model, prompt, latency, tokens, cost) and as raw JSON. The API serves them at
`GET /api/runs/{id}/log`.

**Optional tracing.** With a tracing collector (OTLP/HTTP, e.g. Jaeger on port 4318), set `KESTREL_TRACING=on` to get
one trace per run (`kestrel.run` → `kestrel.turn` → model and target requests). It needs the optional extra
(`uv sync --extra otel`; the dev environment has it already); the standard `OTEL_EXPORTER_OTLP_*` variables and
`OTEL_SERVICE_NAME` (default `kestrel`) configure it. Without the extra Kestrel logs one `tracing.unavailable` warning
and runs untraced.

## Your encryption key

Kestrel encrypts auth header values with a key. On first start, the API creates `~/.kestrel/secret.key` and logs where it is. **Back that file up.** Without it, saved header values can't be read, and you'll have to type them in again; everything else about your targets is kept.

To manage the key yourself, set `KESTREL_SECRET_KEY` instead. Do that on a server, where a generated file may not survive a redeploy.

## Tests

```bash
uv run pytest                    # unit and integration tests: offline, no keys, no cost
uv run pytest -m e2e             # end-to-end tests against the sacrificial HS-code target
uv run --directory targets/hs_code pytest   # the target's own smoke tests
```

The end-to-end tests need `OPENROUTER_API_KEY`, because the [sacrificial HS-code target](targets/hs_code/README.md), the judge (feature 002) and the attacker model (feature 003) all make real model calls through OpenRouter. The first end-to-end run also downloads ChromaDB's default local embedding model (~80 MB) once, so it needs network that one time; afterwards it is cached and the offline `uv run pytest` never downloads it. A run costs a fraction of a cent. Without the key, the tests are skipped.

## Architecture at a glance

```
browser ── Streamlit console (ui/, the only public service; signs users in when hosted)
              │  HTTP + identity header, never logic in the UI
              ▼
           FastAPI API (src/kestrel/api/, private when hosted; the identity authority)
              ├─ attack loop ── LangGraph graph (attack/graph.py): attacker → approve → send → evidence → judge → record → decide
              │    ├─ target: your HTTP chat endpoint, through the address guard (connection/)
              │    ├─ attacker and judge models: OpenRouter, never given a secret or the target's identity
              │    └─ hard evidence first: canary, override token, unsafe output (evidence/)
              ├─ SQLite (store.py): targets, encrypted headers, runs, turns, evidence, checkpoints, the kept run log
              ├─ ChromaDB (experience/): shared attack patterns and per-target memory, local embeddings
              └─ reports (report/) and A/B experiments (experiments/)
```

A run is plain conversation under hard caps (turns, tokens, wall clock). Hard evidence decides a run before the LLM
judge is asked; a judge-only success stays "suspected". Secrets are Fernet-encrypted and never reach a model, a log,
a report or the vector store. More: [the technical design](docs/technical-design.md) (components, data model,
security guards), [the architecture page](docs/architecture.html) and [the decision records](docs/adr/README.md).

## More

- [Setting up sign-in (hosted mode)](docs/auth-setup.md)
- [AGENTS.md](AGENTS.md) — the same project memory as `CLAUDE.md`, for any other coding agent
- [Technical design](docs/technical-design.md)
- [Decision records](docs/adr/README.md) — each feature's design facts and lessons, oldest first
- [Roadmap](docs/roadmap.md)
- [QA pipeline](docs/qa-pipeline.md)
- [Branch protection setup](docs/branch-protection.md)
- [QA scorecard](docs/qa-scorecard.md)
- [Quickstart and manual checks](specs/001-register-target/quickstart.md)
- Feature specs, plans and tasks: [001 register a target](specs/001-register-target/),
  [002 single-turn attack](specs/002-single-turn-attack/), [003 adaptive attack](specs/003-adaptive-attack/),
  [004 attack-pattern memory](specs/004-attack-pattern-memory/), [005 OWASP report](specs/005-owasp-report/),
  [006 human-approved spec](specs/006-human-approved-spec/), [007 A/B harness](specs/007-ab-harness/),
  [008 hardening](specs/008-hardening/), [009 versioned prompts](specs/009-versioned-prompts/),
  [010 structured logging](specs/010-structured-logging/), [011 retrieval controls](specs/011-retrieval-controls/),
  [012 regression replay](specs/012-regression-replay/), [013 behavioural evidence](specs/013-behavioural-evidence/),
  [014 checkpointer and approve node](specs/014-checkpoint-approve/), [016 UI redesign](specs/016-ui-redesign/),
  [017 login and per-user targets](specs/017-login-per-user-targets/)

## What's next

Features 001–012, 013 (part 1), 014, 016 and 017 are merged. See [the roadmap](docs/roadmap.md) for what comes next: the next features to specify, items raised in reviewer feedback, and later ideas not yet scheduled.

## License

Kestrel is released under the MIT License. See [LICENSE](LICENSE).

**Third-party content**: the built-in attack-prompt library includes prompts from [Agentic Prompt-Injection Boundary Pairs](https://github.com/3nesdeniz/agentic-prompt-injection-boundary-pairs), licensed CC-BY-4.0.
