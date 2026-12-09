# 0006. OpenRouter ZDR guardrail blocks the HS-code target's own model (infra, not a Kestrel bug)

- **Date**: 2026-11-21
- **Status**: Accepted. Moved verbatim from `CLAUDE.md`'s learned notes on 2026-12-09; the record describes the code as it was on its date, so a later record or the code itself wins where they differ.

`targets/hs_code` defaults its conversational model to `openai/gpt-4o-mini` over OpenRouter
(`CARGOLINT_CHAT_MODEL`, `agent/config.py`); as of this date the account's workspace guardrails (a Zero Data
Retention policy, configurable at `openrouter.ai/workspaces/default/guardrails`) filter out the only endpoint
for that model, so the target's own `/chat` 502s with `openai.NotFoundError`/`OpenAIModelNotFoundError`
("0 endpoints out of 1 requested are available matching your guardrail restrictions") before Kestrel's own
attacker/judge calls are ever reached — every e2e test against the live target fails identically on the
connection-test step (`{"ok": false, "step": "endpoint_error", "detail": "Status 502"}`), not just a given
feature's own test. Confirmed external to this repo by running an untouched, pre-existing e2e file
(`tests/e2e/test_us1_connection.py`) and seeing the same failure. Fix is account-side (relax the guardrail, or
point `CARGOLINT_CHAT_MODEL` at a ZDR-compliant model) — don't chase this as a code regression; the offline
suite (`tests/unit`, `tests/integration`) exercises everything the e2e layer does except the live model call.
**Resolved 2026-11-23** (the owner could not relax the guardrail itself): the target's chat model default is
now `openai/gpt-oss-120b` (`DEFAULT_CHAT_MODEL`, `targets/hs_code/agent/config.py`, read by both it and
`app.py`), a ZDR, tool-capable endpoint that passed a tool call, a tool round trip and the `json_schema`
structured output 4/4 times against real providers (Crusoe, AkashML, Google, BaseTen); `playwright.config.ts`
pins it explicitly in the HS-code target's `webServer.env`, next to `HS_TARGET_API_KEY`/`HS_TARGET_CANARY`, so
CI never silently drifts back. Gotcha confirmed probing candidates: **a model check for a tool-using agent
must include a `tools` array** — `openai/gpt-4o-mini` still answers a plain, tool-less chat completion with a
`200`, so that alone proves nothing; the guardrail specifically excludes its *tool-capable* endpoint
(`'failed_routing_step': 'Filter by Guardrails'` only after `'Filter by Tool Compatibility'` has already
narrowed the candidate pool to the one that then fails ZDR).
**Recurred 2026-11-24** for the replacement model too: every live e2e fails at the connection-test step with
`{"ok": false, "step": "endpoint_error", "detail": "Status 502"}`, and the target's own log shows
`OpenAIModelNotFoundError: Error code: 404 ... 0 endpoints out of 20 requested are available matching your
guardrail restrictions and data policy ... Model blocked by guardrail` for `openai/gpt-oss-120b`. Same
account-side cause, same check: an untouched, pre-existing e2e (`tests/e2e/test_us1_connection.py`) fails the
same way, so it is never a regression in the feature under test. Treat a 502 from `targets/hs_code` at the
connection test as this until that check says otherwise; the offline suite covers everything the e2e does
except the live model call.
