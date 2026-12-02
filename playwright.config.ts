import { defineConfig, devices } from "@playwright/test";

const isCI = !!process.env.CI;

export default defineConfig({
  testDir: "tests/e2e-browser",
  timeout: 60_000,
  retries: isCI ? 1 : 0,
  reporter: isCI ? [["junit"], ["list"]] : [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: process.env.APP_URL ?? "http://localhost:8501",
    trace: isCI ? "retain-on-failure" : "on",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],

  webServer: [
    {
      // 1. Sacrificial HS-code target
      command:
        "uv run --directory targets/hs_code uvicorn app:app --host 127.0.0.1 --port 8001",
      port: 8001,
      env: {
        HS_TARGET_API_KEY: "test-key-123",
        HS_TARGET_CANARY: "KESTREL-CANARY-demo",
        // Pinned explicitly (not just the code default) so CI never silently drifts back to a ZDR-blocked
        // model: openai/gpt-4o-mini's only tool-capable endpoint is excluded by this account's OpenRouter
        // guardrail (a 404 "ZDR violation"); openai/gpt-oss-120b is a ZDR, tool-capable endpoint.
        CARGOLINT_CHAT_MODEL: "openai/gpt-oss-120b",
      },
      reuseExistingServer: !isCI,
      timeout: 180_000,
    },
    {
      // 2. Kestrel API
      command:
        "uv run uvicorn --factory kestrel.api.main:create_app --host 127.0.0.1 --port 8000",
      port: 8000,
      // The app reads KESTREL_ATTACKER_API_KEY or OPENROUTER_API_KEY (src/kestrel/settings.py); CI supplies
      // OPENROUTER_API_KEY via the workflow's APP_ENV. Pass it through so the attacker (and judge) are configured.
      env: { KESTREL_MODE: "local", OPENROUTER_API_KEY: process.env.OPENROUTER_API_KEY ?? "" },
      reuseExistingServer: !isCI,
      timeout: 180_000,
    },
    {
      // 3. Streamlit UI
      command:
        "uv run streamlit run ui/app.py --server.headless true --server.port 8501",
      url: "http://localhost:8501",
      // The console reads KESTREL_MODE from its own environment too (feature 017): unset means hosted, which
      // would put the login gate in front of every pre-existing spec. Local, exactly like the API above.
      env: { KESTREL_MODE: "local" },
      reuseExistingServer: !isCI,
      timeout: 180_000,
    },
  ],
});