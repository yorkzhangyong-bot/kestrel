# Contract: settings, secrets and start-up behaviour

## API process (`load_settings`, FR-006, FR-007, FR-010, FR-031)

| Variable | Form | Default | Refuses to start when |
|----------|------|---------|-----------------------|
| `KESTREL_ALLOWED_EMAILS` | comma-separated emails; each stripped and lower-cased; empties dropped | empty | an entry has no `@` |
| `KESTREL_ADMIN_EMAILS` | same; order kept (the first entry is the first admin) | empty | an entry has no `@` |
| `KESTREL_DEMO_ENABLED` | `on` / `off` | `off` | any other value |
| `KESTREL_DEMO_EMAIL` | one email, normalised | unset | the demo is on and it is unset; it is on the admin list |
| `KESTREL_DEMO_TARGET_ID` | a positive whole number | unset | not a positive whole number |
| `KESTREL_DEMO_MAX_RUNS` | a positive whole number | `10` | zero, negative or not a number |

Local mode parses them (a bad value still refuses, so a typo is caught early) and then ignores them for access:
no allow-list, no owner checks, the demo off (FR-001); only the adoption step below still runs.

Start-up, after the store opens (D11):

1. The migration to version 13 (data-model.md), which adopts every unowned target for the first admin when one
   is configured.
2. Hosted mode, the demo on and `KESTREL_DEMO_TARGET_ID` set → that one target's owner becomes the demo email
   **only when the target is unowned, owned by an admin or already owned by the demo** (`demo.target_assigned`,
   INFO); a target owned by anyone else is left as it is (`demo.target_refused`, WARNING, `target_id` only); the id
   names no target → `demo.target_missing` (WARNING, `target_id`); the demo account already owns another target
   of that name key → the target keeps its owner and one `owner.name_collision` (WARNING, `target_id` and
   `existing_target_id`) is logged (FR-023); start-up continues in every case and touches no other target (owner
   decisions A and the review round). The demo user then sees only the target the setting names while the demo
   owns it; an earlier demo-owned target stays visible to admins only.
3. In either mode, adoption of unowned targets by the first admin when one is configured (idempotent; a name
   collision → `owner.name_collision`, WARNING, the two ids, the target stays unowned) (FR-020, FR-023).
4. Hosted mode with no allowed email, no admin and the demo off → `auth.nobody_allowed` (WARNING; its constant
   message names `KESTREL_ALLOWED_EMAILS`, `KESTREL_ADMIN_EMAILS` and `KESTREL_DEMO_ENABLED` — names only) and
   start-up continues; every sign-in is then refused and lands on the console's no-access page (FR-010).

## Console process (`ui/screen.py`, owner decision B)

| Variable | Form | Default |
|----------|------|---------|
| `KESTREL_MODE` | `local` / `hosted` | hosted (any value but `local` is hosted) |
| `KESTREL_DEMO_ENABLED` | `on` shows "Try the demo" | off |
| `KESTREL_DEMO_EMAIL` | the demo session's identity | unset (the demo button then signs nobody in and the API refuses) |
| `KESTREL_API_URL`, `KESTREL_API_TOKEN` | unchanged | |

## `.streamlit/secrets.toml` (console; FR-012, FR-013)

```toml
[auth]
redirect_uri = "https://<console host>/oauth2callback"
cookie_secret = "<a long random string, at least 32 characters>"
client_id = "<client id>"
client_secret = "<client secret>"
server_metadata_url = "https://<issuer>/.well-known/openid-configuration"
# client_kwargs = { prompt = "login" }     # optional: always ask the provider for a fresh login
```

The file is ignored by git; `.streamlit/secrets.example.toml` carries these keys with placeholders. The default
(unnamed) provider form is used, so `st.login()` takes no provider name and the provider is named only here.

## CI replay script (`scripts/check_replay.py`, FR-039)

| Variable | Meaning |
|----------|---------|
| `KESTREL_API_URL`, `KESTREL_API_TOKEN` | unchanged |
| `KESTREL_CI_USER` | optional: the identity to send |
| `KESTREL_ADMIN_EMAILS` | fallback: its first entry is sent when `KESTREL_CI_USER` is unset |

Neither set → no identity header (local mode); a hosted API then refuses (exit 3).

## Dependency (FR-015)

`pyproject.toml` `[project] dependencies` gains `"authlib>=<the release current at lock time>"` — at least 1.3.2
(Streamlit's own floor), but pinned at the current release so the floor admits no release with a published
advisory — with the comment: *Authlib is the OpenID Connect client Streamlit's `st.login` requires (feature 017);
no provider-specific SDK.* `uv.lock` follows.

## `.env.example` (FR-050)

The settings reference the README points to gains every new setting with a one-line comment each: the six API
settings above, `KESTREL_CI_USER`, and a note on `KESTREL_MODE`, `KESTREL_DEMO_ENABLED` and `KESTREL_DEMO_EMAIL`
that the console process reads them too and must carry the same values.

## Streamlit options the deployment never sets (FR-052)

`server.trustedUserHeaders` (a request header would override the sign-in cookie and forge the identity) and
`server.unsafeMetricsUserAttributes` (emails would be published on the unauthenticated metrics endpoint). The
console's public origin must equal the origin of the `[auth]` `redirect_uri`, or the sign-in cookie is not
accepted.
