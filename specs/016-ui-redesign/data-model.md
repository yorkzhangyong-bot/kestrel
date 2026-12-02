# Data model — 016 Streamlit UI Redesign

No stored data changes: no schema, no API field, no endpoint. Everything below lives in the screen's session or is
derived on the fly from responses the API already returns (`contracts/verdict-labels.md`,
`contracts/pages-and-layout.md`).

## Session state (per browser session)

Today's keys are kept with today's meaning; the new ones are marked.

| Key | Type | Set by | Cleared by | Notes |
|-----|------|--------|------------|-------|
| `config` | dict | `load_config` | never (a failure is not cached) | `GET /api/config` |
| `targets` | list or None | `load_targets` | a save, delete, run, replay, resume, stop, decision (reload) | `GET /api/targets` |
| `families` | list | `load_families` | never | `GET /api/attack-families` |
| `prompts` | dict family → list | `load_prompts` | never | `GET /api/attack-prompts` |
| `runs` | list or None | `load_runs` | a target switch, a run, replay, resume, stop, decision | `GET /api/targets/{id}/runs`, newest first |
| `form_id` | str | `new_form_id` | — | a fresh uuid on target switch, save, delete |
| `display_name`, `url`, `method`, `body_template`, `response_path`, `permission`, `description` | widget values | `init_form`/`fill_form` and the user | `fill_form` | `persist_state="session"` (new) |
| `headers` | list of rows `{name, value, stored, readable}` | `fill_form`, add/remove | `fill_form` | the typed values leave after a save |
| `canaries` | list of rows `{value}` | `fill_form`, add/remove | `fill_form` | |
| `header_name_<i>`, `header_value_<i>`, `canary_<i>` | widget values | the user | `reset_*_widgets` on row changes | `persist_state="session"` (new) |
| `loaded_target` | dict or None | `fill_form` | `fill_form(None)` | the target detail |
| `target_select` | int | the picker | a failed load, a delete | `0` = New target |
| `errors` | dict field → message | the API's 422s | `clear_messages` | |
| `notice`, `done`, `run_notice`, `replay_notice`, `resume_stop_notice`, `experiment_notice` | str or None | the actions | `clear_messages` / after showing | |
| `result` | dict or None | `run_pending_test` | `fill_form` | the connection-test result |
| `pending_test`, `pending_run`, `pending_replay`, `pending_resume`, `pending_stop`, `pending_decision`, `pending_experiment` | payload or None | the `start_*` callbacks | the matching `run_pending_*` (claimed before the call) | unchanged shape; `pending_run.ask_before_each_turn` is true only when the mode is Adaptive |
| `run_result` | dict or None | `run_pending_run/resume/stop/decision` | `fill_form` | the run detail of the run just acted on; the e2e tests read it |
| `replay_result` | dict or None | `run_pending_replay` | a failed replay | the replay run's detail |
| `attack_mode`, `use_prior_experience`, `ask_before_each_turn`, `attack_family`, `attack_prompt` | widget values | the user | — | `persist_state="session"` (new); the tick is kept, the request carries it only in Adaptive mode |
| `open_run` | int or None | the "Open a run" selectbox, re-seeded from `run_selection` before it renders | — | `persist_state="session"` (new); its `on_change` sets `run_selection` |
| `run_selection` | int or None | a finished run, a recent-run click, a newly selected row, the selectbox, the source link, the Replay button (the replayed source, so it stays shown) | `fill_form` | new (part 1); the run both pages show (research D13) |
| `runs_table_<target id>_<epoch>` | dataframe selection state | the user's row click (or a test) | a new key (new target, or an epoch bump) | new (part 2) |
| `runs_table_prev` | list of row indexes | the Results body after reading the table's selection | a target switch; `reload_runs()` after a run, replay, resume, stop or decision | new (part 2); the remembered previous selection the body compares against |
| `runs_table_epoch` | int | bumped when `run_selection` changes through anything but the table, and by `reload_runs()` after a run, replay, resume, stop or decision (the rows shift; Streamlit keeps a dataframe's selection by key) | — | new (part 2); re-keys the table so no stale highlight remains |
| `pending_switch` | page path or None | the "Replay of run #N" link's callback on Attack | the page body, which switches | new (part 1, research D24) |
| `report_md`, `report_html` | str or None | Generate report | `fill_form` | |
| `confirm_delete` | bool | Delete target / Cancel / Confirm | `fill_form` | |
| `experiment_id` | int or None | `run_pending_experiment` | — | the experiment the result card follows |
| `exp_target`, `exp_mode`, `exp_families`, `exp_reps`, `exp_cap_*`, `arm_a_*`, `arm_b_*` | widget values | the user | — | `persist_state="session"` (new) |

## Derived values (never stored)

### Verdict label

`verdict_label(run) -> str | None` over `failure_step`, `verdict`, `hard_evidence`, `run_state`
(`contracts/verdict-labels.md`, first matching row). `LABELS: dict[str, tuple[str, str]]` maps each of the eight
labels to `(background, text)`; `BADGE_CSS` is one complete `<style>` block with the `.kbadge` rule.

### Turn badge

`turn_label(turn, evidence_items) -> str | None` over `turn.position`, `turn.judge_verdict` and the evidence
items' `turn`. The replay comparison's per-turn cells use it with each side's own items (research D25); the
Verdict row uses `verdict_label` over each side's verdict and hard-evidence flag.

### Banner

`banner(run) -> (badge label or None, alert kind, text)`: the alert kind from `BANNERS[label]` (label → alert
kind, the contract's table); the text in the "Lead · detail" form with today's facts (`evidence_labels` joined
by " + ", `succeeded_turn`, `judge_model`, the `STOPPED` tail, `failure_message`, `idle_stop_at` only when set,
`len(detail["turns"]) + 1` for a resumable run — never `turns_used`, which is null for every in-progress run —
`pending_turn.turn` for a paused one). For a replay run with a `replay_outcome`, the lead and the alert kind come
from the outcome and the detail from the same facts; the badge is always `verdict_label(run)`.

### Metrics row

Turns `<turns_used> / <turn_budget>`, Tokens `<tokens_used>`, OWASP `<class code>`, Stopped (words, never the raw
`stopping_condition`: a cap's `STOPPED` words, a success the run's own verdict label — `confirmed` or `suspected`,
never "succeeded" — and any other recorded value, `attacker_failed` or `interrupted`, with its underscores replaced
by spaces; `STOPPED` gains no entry) — each value "—" only when the field is null (`turns_used`, `tokens_used` and `stopping_condition` are written only
when a run finishes, so every paused, resumable, stoppable or running run shows "—" there); `1 / 1` for a
finished single-turn run's turns.

### Attention set and the run selection resolution (Attack page)

```
attention = [r for r in runs if r["run_state"] in {"paused", "resumable", "stoppable"}]   # the runs with idle_stop_at set
shown = run_selection
        or (run_result["id"] if run_result else None)     # an action or a test placed a run without a selection
        or (attention[0]["id"] if attention else None)   # the list is already attention-first, newest first
        or (runs[0]["id"] if runs else None)
```

The detail is `run_result` when its id equals `shown`, else `api_client.get_run(shown)`.

Part 1 shipped the first two steps (`run_selection`, else `run_result["id"]` when a `run_result` exists with no
selection — an action or a test placed it directly — else nothing); part 2 adds the attention-first and newest
fallbacks after them (T039), keeping the `run_result` step, which the tests that inject a run detail directly
rely on (analysis finding I1).

### Status bar

From the selected target summary and the runs list: `confirmed = count(finding and hard_evidence)`,
`suspected = count(finding and not hard_evidence)`, `runs = len(runs)`, `last_hit = (owasp_category,
started_at)` of the newest finding or None, `waiting = count(run_state in {paused, resumable, stoppable})` (the
attention set).

### Heat map tiles

`tile_states(runs) -> list[tuple[code, name, state]]` over the ten static classes and the finished, non-replay
runs (`mode != "replay" and run_state == "finished"`): family tiles by the worst label; the LLM05 tile by the
detector rule (`contracts/verdict-labels.md`); `state ∈ {confirmed, suspected, held, unclear, error, not tested,
see report}`; "Classes tested" = tiles whose state is not "not tested".

### Runs-by-verdict charts (Results and Profile)

`{label: count}` over the target's non-replay runs that have a label, in label order, with the label's background
colour as the bar colour (a wide frame: one column per label present, the counts on the diagonal, the labels as an
explicit `label` column passed as `x=`, `color=[…]` in the same order, and `x_label=""`, `y_label=""`). Replays are excluded, like the cards and the
heat map; the Profile tab's by-verdict chart is the same series.

### Recent runs

The first five of the runs list ordered attention-first (the attention set first), newest first within each
group — today's `render_runs` ordering. Button labels: `<started_at[:16] with T→space> · <prompt_title> · <label
or 'in progress'>`, plain text.

### Hard caps (read-only)

Three plain-text lines from `config["adaptive"]`: `max_turns`, `token_budget`, `time_limit_s`.

### Experiments extras

Progress: `completed_runs / planned_runs` from `GET /api/experiments/{id}/status` (0 when planned is 0). Arm
chart: `{arm label: {confirmed: successes, suspected: successes}}` from the result's arms. Past experiments: the
`GET /api/experiments` summaries (id, status, mode, created_at, finished_at), newest first.

## Static tables in `ui/screen.py`

| Name | Content | Kept in step by |
|------|---------|-----------------|
| `REFERENCE_CSS`, `BADGE_CSS`, `CSS` | the reference's style block verbatim; one separate badge `<style>` block (part 2 only); `CSS` = the reference alone in part 1, the concatenation in part 2 | `tests/unit/test_ui_theme_and_css.py` (ast-extracted from `docs/ui/mockup.py`) |
| `LABELS` | eight labels and hex pairs | `tests/unit/test_ui_verdict_labels.py` (parses `contracts/verdict-labels.md`) |
| `BANNERS` | label → alert kind (the banner text is implementation, never compared) | the same contract test |
| `OWASP_CLASSES` | ten `(code, name)` pairs | `tests/unit/test_ui_owasp_classes.py` (imports `kestrel.report.owasp`) |
| `NEUTRAL_TILE` | `("#1b2230", "#8b95a7")` | the labels contract test |
| `API_CALLS` (test-side allow-list) | today's `api_client` function names | `tests/unit/test_ui_safety.py` (FR-056) |
| `MODE_CAPTIONS`, `METHODS`, `PERMISSION_LABEL`, `STORED_PLACEHOLDER`, `UNREADABLE_PLACEHOLDER`, `NEW_TARGET`, `SIDEBAR_FIELDS`, `RUN_BLOCK_MESSAGES`, `STOPPED`, `OUTCOME_LABELS`, `LOG_COLUMNS` | today's constants, moved | the existing tests |
