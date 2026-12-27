import { defineConfig } from "@playwright/test";

const API = "http://127.0.0.1:8931";
const python = process.platform === "win32" ? ".venv\\Scripts\\python" : ".venv/bin/python";

// Starts everything itself. Needs a migrated and loaded database in E2E_DATABASE_URL, which must
// not hold real data, and a frontend built with NEXT_PUBLIC_API_BASE_URL set to the API above.
export default defineConfig({
  testDir: "tests",
  timeout: 90_000,
  expect: { timeout: 20_000 }, // Laptops slow down a lot while a browser is running.
  workers: 1,
  reporter: "list",
  use: { baseURL: "http://localhost:8933", channel: process.env.CI ? undefined : "chrome", trace: "retain-on-failure" },
  projects: [
    { name: "desktop", use: { viewport: { width: 1280, height: 800 } } },
    { name: "phone", use: { viewport: { width: 375, height: 700 }, hasTouch: true } },
  ],
  webServer: [
    { command: "node tests/fake-llm.mjs", url: "http://127.0.0.1:8932" },
    {
      command: `${python} -m app`,
      cwd: "../backend",
      url: `${API}/health/live`,
      env: {
        APP_PORT: "8931",
        APP_CORS_ORIGINS: "http://localhost:8933",
        DATABASE_URL: process.env.E2E_DATABASE_URL ?? "",
        LLM_PROVIDER: "openai_compatible",
        LLM_BASE_URL: "http://127.0.0.1:8932",
        LLM_MODEL: "fake-model-for-browser-tests",
        LLM_API_KEY: "",
        ADMIN_KEY: "browser-tests-admin-key-only",
        WEATHER_ENABLED: "false",
        SIMULATOR_STEP_SECONDS: "2",
        RATE_LIMIT_EVAL_TOKEN: "1000",
        RATE_LIMIT_AUTH: "1000",
        RATE_LIMIT_ADMIN: "1000",
      },
    },
    { command: "node node_modules/next/dist/bin/next start -p 8933", url: "http://localhost:8933" },
  ],
});
