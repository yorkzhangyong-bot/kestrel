# Contract: run content never becomes markup (feature 016)

The screen renders hostile text by design. These rules (`spec.md` FR-041 to FR-046, FR-056) are the testable
form of the owner's requirement 8 and of the rule every earlier screen contract carried: text that came from a
target, an attacker, a judge or the memory is shown only through elements that render it literally.

## Plain-text elements

`st.text(...)` and `st.code(..., language=None, wrap_lines=True)` — inside or outside a chat bubble. Nothing else
may receive run-derived text: not `st.markdown`, `st.write`, `st.caption`, `st.html`, `st.title`,
`st.subheader`, an alert (`st.error`/`st.warning`/`st.info`/`st.success`), a button label, an expander label, a
tab label, a selectbox option, a metric value, or any f-string that ends up in one of those.

## Run-derived text (by API field)

| Surface | Fields that are run-derived |
|---------|-----------------------------|
| Run detail | `prompt_text`, `reply_text`, `reason`, `turns[].attacker_message`, `turns[].reply_text`, `turns[].judge_reason`, `turns[].judge_progress`, `evidence[].detail`, `pending_turn.message` |
| Run log | every value of `lines[]` (shown as table cells and as a JSON code block, as today) |
| Profile | `recent[].summary` |
| Connection test | `reply_text`, `detail` |
| Report | `report_md` — rendered as Markdown by design (feature 005): the API fences run-derived content and the preview keeps `unsafe_allow_html=False`, so raw HTML is escaped (FR-043) |

API-composed constants (`evidence[].line`, `failure_message`, `replay_blocked_reason`, `replay_advisory`, the
three notices, `multi_turn_caption`, the comparison cells, the experiment `diff`/`order`/`warming`/`caveat`
strings, `stopped_reason`) are Kestrel's own wording and may stay in the elements today's screen uses for them.
Library data (prompt titles, family labels, class strings) and configuration (model names, versions) are not run
output. A target's name is user text: it is escaped wherever it enters HTML (the status bar) and shown in a
plain-text element as the Targets card's title; the picker's option label and the needs-attention caption keep
today's elements.

## The four HTML sites

`unsafe_allow_html=True` is passed at exactly four call sites, all in `ui/screen.py`:

| Function | What it renders | Dynamic values | Rule |
|----------|-----------------|----------------|------|
| `inject_css()` | `REFERENCE_CSS` (the reference's `<style>` block verbatim) followed by `BADGE_CSS` (one separate, complete `<style>` block with the `.kbadge` rule) | none | static |
| `status_bar(target, runs)` | `div.kbar` | target name, counts, class code, timestamp | every value through `html.escape(str(v), quote=True)` |
| `heat_map(states)` | `div.kgrid` of ten `div.ktile` | class codes and names (the static table), state names, colours (the contract table) | every value through `html.escape` |
| `badge(label)` | one `span.kbadge` | the label | `label in LABELS` is asserted; the label is escaped anyway; nothing else is accepted |

Each site is a function with no run-derived parameter: `status_bar` and `heat_map` take the target summary and
the run summaries and read only the fields named above; `badge` takes a label. The report preview
(`st.markdown(report_md, unsafe_allow_html=False)`) is not a site, which is how the same static test proves
FR-043.

## The API surface the screen may use (FR-056)

The screen calls only today's `ui/api_client.py` functions: `get_config`, `test_connection`, `list_targets`,
`save_target`, `get_target`, `update_target`, `delete_target`, `attack_families`, `attack_prompts`, `run_attack`,
`resume_run`, `decide_run`, `stop_run`, `list_runs`, `get_run`, `replay_run`, `get_run_log`, `get_profile`,
`get_report`, `create_experiment`, `list_experiments`, `experiment_status`, `experiment_result`,
`experiment_report`, plus the two other public names the module defines and the screen legitimately reads: the
exception class `ApiError` (read 24 times by today's `ui/app.py`) and the URL helper `base_url`. A unit test walks
the AST of every file under `ui/` and asserts that every attribute read on the `api_client` module is one of
these 26 names, and that the set of public names `ui/api_client.py` defines (functions and classes not starting
with `_`, plus `DEFAULT_API_URL`) equals this list plus that constant — so no endpoint can be added unnoticed.

## Tests that enforce this

- **Static** (`tests/unit/test_ui_safety.py`): walks the AST of every `*.py` under `ui/`; every keyword
  `unsafe_allow_html=True` must sit inside a function definition named `inject_css`, `status_bar`, `heat_map` or
  `badge` in `ui/screen.py`, and nowhere else; no call passes `use_container_width`; no file imports `kestrel`
  or a `mockup` module (the widened boundary test lives in `tests/integration/test_ui_boundary.py`); every
  `api_client.<name>` read is in the allow-list above.
- **Behavioural** (`tests/integration/test_ui_plain_text.py`): a reply, an attacker message, a judge note, an
  evidence detail, a log line, a memory summary, a pending message and a connection-test reply and detail that
  each contain markup and a script tag are rendered on every surface (the Attack run view's bubbles and panels,
  the Results opened run, the connection-test card, the Profile tab, the Log expander) and each appears only in a
  `text` or `code` element and in no `markdown`/`html`/alert/caption element (today's
  `test_a_hostile_reply_is_shown_as_code_never_markdown` pattern, extended to the bubbles). A target whose name
  contains markup produces the escaped form in the status bar's markdown value and no raw tag anywhere; every
  badge markdown value is one of the eight labels; the heat map's HTML contains only the escaped forms of the
  class names fed in.
- **Secrets**: the header value inputs stay `type="password"` with the stored and unreadable placeholders
  (`tests/integration/test_ui_pages.py::test_header_values_stay_masked_with_their_placeholders`, 016/FR-045);
  no test fixture's auth value appears in any rendered element (today's `test_ui_manage.py` checks stay).
