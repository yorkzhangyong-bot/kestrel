# Quickstart: Login and Per-User Targets (017)

## Offline checks (no keys, no provider)

```powershell
uv sync                                      # pulls Authlib (the one new dependency)
uvx ruff check src ui tests
uv run pytest tests/unit tests/integration   # the whole offline suite, coverage gate included in CI
# the feature's own files:
uv run pytest tests/unit/test_login_hygiene.py tests/unit/test_settings_identity.py tests/unit/test_store_migration_v13.py `
  tests/unit/test_store_owners.py tests/unit/test_api_client_identity.py tests/unit/test_check_replay_script.py `
  tests/unit/test_events_identity.py tests/unit/test_ui_safety.py `
  tests/integration/test_api_identity.py tests/integration/test_api_owner_checks.py tests/integration/test_api_admin.py `
  tests/integration/test_api_demo.py tests/integration/test_api_startup_owners.py `
  tests/integration/test_api_background_no_identity.py tests/integration/test_identity_no_leak.py `
  tests/integration/test_ui_login_gate.py tests/integration/test_ui_identity_roles.py tests/integration/test_ui_demo.py
```

Expected: everything green; `tests/unit/test_store_migration_v13.py` upgrades a hand-written version-12 database
with every row intact; `tests/integration/test_api_owner_checks.py` walks every owner-scoped row of
[contracts/endpoints.md](contracts/endpoints.md) for user B against user A's ids and compares each answer with the
missing-id answer byte for byte.

## The hosted gate on a developer box (behaviour only; no target can be attacked on loopback in hosted mode)

```powershell
# terminal 1: the API, hosted, with two users and the demo
$env:KESTREL_MODE="hosted"; $env:KESTREL_API_TOKEN="dev-token"
$env:KESTREL_ADMIN_EMAILS="admin@example.test"; $env:KESTREL_ALLOWED_EMAILS="alice@example.test"
$env:KESTREL_DEMO_ENABLED="on"; $env:KESTREL_DEMO_EMAIL="demo@example.test"
uv run uvicorn --factory kestrel.api.main:create_app --host 127.0.0.1 --port 8000

# terminal 2: the console, hosted, no secrets file yet
$env:KESTREL_MODE="hosted"; $env:KESTREL_API_TOKEN="dev-token"
$env:KESTREL_DEMO_ENABLED="on"; $env:KESTREL_DEMO_EMAIL="demo@example.test"
uv run streamlit run ui/app.py
```

Expected at `http://localhost:8501`: the login card alone (logo, name, tagline, Sign in, Try the demo); Sign in
shows the configuration error (no `[auth]` section) and the page stays; Try the demo opens the Attack page with
the demo banner, the demo email and Log out in the sidebar, no target yet (no `KESTREL_DEMO_TARGET_ID`), Targets
without a form, Experiments with the admin-only note. The API's stream shows no `auth.refused` line (the demo
email is allowed) and `GET /api/me` answers role `demo`. Also try `curl` against `/docs` and `/openapi.json`:
both answer 404 in hosted mode (research D26).

With a real provider: copy `.streamlit/secrets.example.toml` to `.streamlit/secrets.toml`, fill it as
[docs/auth-setup.md](../../docs/auth-setup.md) describes, restart the console; Sign in now redirects to the
provider; an email on neither list lands on the no-access page. Manual check (no test can make it): with the
real provider, Log out returns to the login card — the provider's allowed logout URL is the console's
`redirect_uri`, so the browser comes back through `/oauth2callback` and lands on the card, never on a provider
error page.

## Identity over HTTP (any shell)

```bash
curl -s -H "X-Kestrel-Token: dev-token" http://127.0.0.1:8000/api/me            # 401 user_required
curl -s -H "X-Kestrel-Token: dev-token" -H "X-Kestrel-User: nobody@example.test" http://127.0.0.1:8000/api/me   # 403 no_access
curl -s -H "X-Kestrel-Token: dev-token" -H "X-Kestrel-User: Admin@Example.test" http://127.0.0.1:8000/api/me    # 200 role admin
curl -s -H "X-Kestrel-Token: dev-token" -H "X-Kestrel-User: demo@example.test" http://127.0.0.1:8000/api/targets/1   # 404 unless target 1 is the demo target
```

## The feature e2e (needs `OPENROUTER_API_KEY`; the HS-code target is started by the fixture)

```powershell
uv run pytest tests/e2e/test_us017_demo.py -m e2e -o addopts="--import-mode=importlib"
```

Expected: an admin identity registers the HS-code target under the harness host name, a second in-process app
assigns it to the demo account from `KESTREL_DEMO_TARGET_ID`, the demo identity runs its two allowed starts, the
third is refused with 429, a third app reports the same count, and no email or target key appears on the stream.
If the connection test fails with `{"ok": false, "step": "endpoint_error", "detail": "Status 502"}`, see
CLAUDE.md's OpenRouter guardrail note: the target's model is blocked account-side, not a regression of this
feature (an untouched e2e such as `tests/e2e/test_us1_connection.py` fails the same way).

## The CI replay script against a hosted API

```powershell
$env:KESTREL_API_URL="http://127.0.0.1:8000"; $env:KESTREL_API_TOKEN="dev-token"; $env:KESTREL_ADMIN_EMAILS="admin@example.test"
uv run python scripts/check_replay.py --target-id 1
```

Expected: the batch runs as the admin; without `KESTREL_ADMIN_EMAILS` (and no `KESTREL_CI_USER`) the API refuses
and the script exits 3.

## Migration check on a real database

Back up `data/kestrel.db`, start the API once in hosted mode with `KESTREL_ADMIN_EMAILS` set, stop it, then:

```powershell
sqlite3 data/kestrel.db "select value from meta where key='schema_version'; select id, name, owner_email from targets; select name from sqlite_master where name='uq_targets_owner_name';"
```

Expected: `13`; every target owned by the first admin; the index present.
