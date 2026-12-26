# Testing guide

| What | Command | Needs |
| --- | --- | --- |
| Backend tests | `uv run pytest` in `backend` | PostgreSQL from Docker Compose |
| Docker outage test | The same, with `RUN_DOCKER_TESTS=1` | Docker |
| Style and common mistakes | `uv run ruff check .` in `backend` | |
| Browser tests | `npm run test:e2e` in `frontend` | See below |
| Agent quality | `uv run python ../evals/run.py` in `backend` | A running backend with an LLM key |

Tests that need PostgreSQL create temporary databases and delete them afterwards. They never touch your data.

## What is real and what is scripted

- **Commerce and MCP tests** use the full dataset, a real server and the official MCP client.
- **Agent tests** also use the real server, database and MCP. Only the model's answers are scripted. They prove that the rules around the model hold, whatever it says.
- **Browser tests** use [a stand-in model](../frontend/tests/fake-llm.mjs) with fixed rules.
- **The evaluation** is the only test of how well a real model behaves. It has not been run with one yet.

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
