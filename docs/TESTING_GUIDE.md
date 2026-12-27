# Testing guide

| What | Command | Needs |
| --- | --- | --- |
| Backend tests | `uv run pytest` in `backend` | PostgreSQL from Docker Compose |
| Docker outage test | The same, with `RUN_DOCKER_TESTS=1` | Docker |
| Style and common mistakes | `uv run ruff check .` in `backend` | |
| Browser tests | `npm run test:e2e` in `frontend` | See below |
| Load | `uv run python ../scripts/load_test.py` in `backend` | A running backend with a test database |
| Agent quality | `uv run python ../evals/run.py` in `backend` | A running backend with an LLM key |

Tests that need PostgreSQL create temporary databases and delete them afterwards. They never touch your data.

## What is real and what is scripted

- **Commerce and MCP tests** use the full dataset, a real server and the official MCP client.
- **Agent tests** also use the real server, database and MCP. Only the model's answers are scripted. They prove that the rules around the model hold, whatever it says.
- **Browser tests** use [a stand-in model](../frontend/tests/fake-llm.mjs) with fixed rules.
- **The evaluation** is the only test of how well a real model behaves. See the [latest report](../evals/results/EVALUATION_REPORT.md).

## Browser tests

They need a separate database with the tables and dataset loaded, because they create users and orders. Create an empty one, set `DATABASE_URL` to it, and run the two loading commands in [README.md](../README.md). Then:

```powershell
cd frontend
$env:NEXT_PUBLIC_API_BASE_URL = "http://127.0.0.1:8931"
npm run build
$env:E2E_DATABASE_URL = "postgresql+asyncpg://USER:PASSWORD@127.0.0.1:15432/twiggy_e2e"
npm run test:e2e
```

They use Google Chrome. Build again without the first setting before you use the app normally.

## Evaluation

The runner sends the 40 sample requests and 10 [hostile or difficult ones](../evals/adversarial.json), each as a new user. It checks dishes against the dataset files, confirms orders, and counts what was really ordered. The report is saved in `evals/results`. If the model is unavailable, no report is written.

Each case can use several model calls, so begin with a few: `--only 1 2 3`. If your provider allows few calls a minute, add `--parallel 1 --pause 30`. Add `--publish` to also show the results on the web app's `/quality` page.

## Load test

Measured on 27 December 2026 on the development laptop, with one backend process and PostgreSQL in Docker. 20 users searched, filled carts and ordered without pause for 30 seconds. The language model was not involved.

| Step | Median |
| --- | --- |
| Search | 1.54 s |
| Add to cart | 1.85 s |
| Preview | 1.16 s |
| Place order | 1.65 s |

For every step, 95% of requests finished within 3.1 seconds. It handled about 14 requests a second with no errors, and placed 99 orders. A hosted server will give different numbers.
