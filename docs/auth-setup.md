# Setting up sign-in (hosted mode)

Kestrel's console signs visitors in through an OpenID Connect provider (Streamlit's own `st.login()`/`st.logout()`,
Authlib underneath); the API decides who is allowed, by email, once the console has one. Local mode (`KESTREL_MODE=local`)
needs none of this — the gate, the provider and every setting below apply to hosted mode only.

## Auth0 first

Auth0 is the quickest path and the one this document walks through in detail; any other OpenID Connect provider
works the same way (see the end of this document).

1. **Create an application** of type **Regular Web Application**.
2. **Allowed Callback URLs**: `https://<console host>/oauth2callback` — the exact `redirect_uri` you will also put
   in `secrets.toml` below.
3. **Allowed Logout URLs**: the **same** `redirect_uri`, `https://<console host>/oauth2callback` — not just the
   console's bare origin. Streamlit's sign-out sends the provider a `post_logout_redirect_uri` equal to the
   validated `redirect_uri` itself, and Auth0 refuses a value that is not on this list; an entry of only
   `https://<console host>/` would make every Log out land on a provider error page instead of back at the login
   card (review finding 10).
4. **Connections**: enable the connection(s) your users will sign in with — the built-in **email** (database or
   passwordless) connection, and/or the **GitHub** social connection. Either way, **require a verified email**:
   on the database connection, disable open sign-ups (or require email verification) so an unverified or
   attacker-registered address can never reach Kestrel; a social connection like GitHub already verifies the
   email itself.
5. Note the **Domain**, **Client ID** and **Client Secret** from the application's settings page, and the
   **metadata URL**: `https://<your-tenant>.<region>.auth0.com/.well-known/openid-configuration`.

## `.streamlit/secrets.toml`

Copy `.streamlit/secrets.example.toml` to `.streamlit/secrets.toml` (git-ignored; never commit it) and fill in:

```toml
[auth]
redirect_uri = "https://<console host>/oauth2callback"
cookie_secret = "<a long random string, at least 32 characters>"
client_id = "<client id>"
client_secret = "<client secret>"
server_metadata_url = "https://<issuer>/.well-known/openid-configuration"
# client_kwargs = { prompt = "login" }     # optional: always ask the provider for a fresh login, never a silent one
```

Four values come straight from the provider (`client_id`, `client_secret`, `server_metadata_url`, and the
`redirect_uri` you registered as the callback URL); `cookie_secret` is yours to generate (any long random string).
The optional `client_kwargs.prompt = "login"` skips the provider's "stay signed in" shortcut and always shows its
own login screen — useful on a shared machine, unnecessary otherwise. Streamlit's own default (unnamed) provider
form is used throughout, so `st.login()` is called with no provider name and this is the only provider Kestrel
ever talks to.

## Why a verified email

Kestrel's API trusts the email the console sends with every request (`X-Kestrel-User`) to decide the caller's
role — admin, allow-listed user, the demo, or refused. An unverified address (one an attacker could register
without proving they control the mailbox) would let anyone claim to be someone already on the allow-list, so the
gate treats `email_verified` as load-bearing: the claim counts as verified only when it is the boolean `true`, or
the string `"true"` in any letter case (some providers send it as a string) — any other present value, or a
missing email, refuses the sign-in outright (the no-access page, never a stack trace).

## Hardening

- **Never set** `server.trustedUserHeaders` or `server.unsafeMetricsUserAttributes` in Streamlit's own
  configuration. Either would let a request header override or forge the sign-in Streamlit itself just validated,
  defeating the whole gate.
- The console's **public origin must equal the `redirect_uri`'s origin** (scheme, host and port). A mismatch is a
  misconfiguration that OpenID Connect's own redirect validation is designed to catch; do not work around it by
  relaxing either side.
- The demo target (`KESTREL_DEMO_TARGET_ID`) must be the sacrificial **HS-code target only** — never a target
  carrying real credentials. The demo identity is a shared, unauthenticated front door by design (FR-033); anyone
  who clicks "Try the demo" can run attacks against whatever target the setting names.

## Any other OpenID Connect provider

Nothing above is Auth0-specific beyond where you find the four values. Any provider that speaks OpenID Connect
Discovery works the same way: register a Regular/Web application with the same callback and logout URL, enable
email and/or a social connection with verified emails required, then fill in the same four `[auth]` values
(`client_id`, `client_secret`, `server_metadata_url` — the provider's own `.well-known/openid-configuration` URL —
and `redirect_uri`) from that provider's own application settings page.

## Settings

See [.env.example](../.env.example) for every environment variable the API and the console read — the two
allow-lists (`KESTREL_ALLOWED_EMAILS`, `KESTREL_ADMIN_EMAILS`), the demo variables
(`KESTREL_DEMO_ENABLED`/`KESTREL_DEMO_EMAIL`/`KESTREL_DEMO_TARGET_ID`/`KESTREL_DEMO_MAX_RUNS`), and the three the
console process reads from its own environment too (`KESTREL_MODE`, `KESTREL_DEMO_ENABLED`, `KESTREL_DEMO_EMAIL`,
which must carry the same values there as on the API).
