# Quickstart — 016 Streamlit UI Redesign

How to run the redesigned screen, what to check on each page, and how to run every test layer. Commands are for
PowerShell from the repository root (bash where it differs).

## Run it

```powershell
uv sync
# terminal 1: the API
$env:KESTREL_MODE="local"; uv run uvicorn --factory kestrel.api.main:create_app --host 127.0.0.1 --port 8000
# terminal 2: the screen (reads .streamlit/config.toml from the repository root: the reference theme)
uv run streamlit run ui/app.py
```

For the live HS-code target, the three-terminal recipe in `README.md` ("Live demo") is unchanged; register the
target on the **Targets** page with the README's values. The reference itself still runs on its own:
`cd docs/ui; uv run streamlit run mockup.py` (fake data, its own theme file).

## What to check, page by page (part 1)

1. **Navigation and sidebar**: four pages — Attack (default), Results, Experiments, Targets; the sidebar is the
   same on each (logo, title, target picker with `name · url` labels, the needs-attention caption, attacker,
   judge and mode captions, Prompt versions); no form field in the sidebar; the status bar at the top of every
   page reads "No target selected" until one is picked.
2. **Targets**: the whole form — display name, purpose, method, URL, body template, response path, auth header
   rows (masked, stored placeholder), canary rows, Test connection, permission box, terms expander, Save, Delete
   with Confirm/Cancel; the connection-test card and the saved-targets table on the right. Type into the form,
   switch to Attack and back: nothing typed is lost.
3. **Attack**: the setup card (mode, prior experience, ask before each turn for Adaptive, family, prompt with the
   "Prompt text" expander open, the read-only "Hard caps" expander with the three configured values in Adaptive
   mode, Run attack), the run view on the right. Run a single-turn attack: the result appears on the right exactly
   as before (banner, prompt and reply as code, evidence, footer, Log). Tick "Ask before each turn" in Adaptive
   mode, switch to Single-turn and run: the run starts (the flag is sent false). On a replay's card, click
   "Replay of run #N": Results opens on the source run; go to Attack and back: Results still shows it.
4. **Results**: the four cards, the Runs tab with today's table and "Open a run", the Report tab (Generate,
   downloads, preview), the Profile tab.
5. **Experiments**: the setup card with every field and both arms; Start; the result card with Refresh, the
   comparison and the download.

## What to check (part 2)

1. **Attack** opens on the first run of the target's attention set (paused, resumable or stoppable) if there is
   one, else its newest; the "Showing run #<id> …" caption says which and why; clicking a recent run (the first
   five of the attention-first list; plain-text label with the label word) swaps it. The run view: one banner row — the label's badge (confirmed red / suspected orange / held green /
   unclear slate / error gray / paused blue / resumable violet / stoppable violet), the "Lead · detail" banner,
   Replay; a replay's lead comes from its outcome ("Held on replay · …"); the metrics row; the bubbles
   (attacker, agent, a badge per turn, the judge note as plain text); a paused run's "not sent yet" bubble with
   Approve / Run to end / Stop; the evidence panel, or "Judge note, not confirmed" for a judge-only success; the
   footer; the Log. The replay comparison's Verdict and Turn cells read as labels.
2. **Results**: five cards (with Classes tested), the ten-tile heat map, the runs-by-verdict chart; click a Runs
   row — the run opens beneath the table; "Open a run" still works; Report and Profile (two charts).
3. **Experiments**: the progress bar, the arm chart beside the metrics, the past-experiments table.
4. **Everywhere**: a judge-only success reads "suspected", never "succeeded"; a reply containing markup shows
   literally.

## Tests

```powershell
# the offline suite (unit + integration), with the coverage gate the CI applies to src
uv run pytest tests/unit tests/integration --cov=src --cov-fail-under=85
# lint (CI uses uvx ruff; uv run ruff is not installed here)
uvx ruff check src ui tests
# this feature's tests only
uv run pytest tests/unit/test_ui_theme_and_css.py tests/unit/test_ui_safety.py tests/unit/test_control_inventory.py tests/integration/test_ui_pages.py tests/integration/test_ui_state_persistence.py tests/integration/test_ui_status_bar.py tests/integration/test_ui_plain_text.py tests/integration/test_ui_boundary.py
uv run pytest tests/unit/test_ui_verdict_labels.py tests/unit/test_ui_owasp_classes.py tests/integration/test_ui_run_view.py tests/integration/test_ui_last_run_on_open.py tests/integration/test_ui_results_page.py tests/integration/test_ui_experiments_extras.py
# the traceability gate as CI runs it on an implementation PR
uv run python scripts/check_traceability.py
```

The e2e layer (needs `OPENROUTER_API_KEY`; the live HS-code target is a known external failure while the
OpenRouter guardrail blocks its model — check an untouched pre-existing e2e fails the same way before chasing it):

```powershell
uv run pytest -m e2e tests/e2e/test_us016_pages.py
```

The browser suite (Playwright; starts the target, the API and the screen itself):

```powershell
npx playwright test
```

## Expected outcomes

- Part 1: every pre-existing UI test passes with its assertions unchanged (only `switch_page` calls added, plus
  the two structural replacements `tasks.md` T010 and T012 name); the
  new theme/CSS, pages, persistence, status bar, safety and inventory tests pass; ruff clean; coverage of `src`
  unchanged (no `src/` change); the browser suite green on the heal workflow.
- Part 2: the label, run view, last-run, Results, OWASP-class and Experiments-extras tests pass; the e2e walks
  Targets → Attack → Results; the generate workflow produces a reviewed browser-test pull request, then heal is
  green; the roadmap item moves to Done.
