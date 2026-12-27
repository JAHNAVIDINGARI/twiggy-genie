# Twiggy Genie

An MCP-native AI food ordering platform, built for the India AI Open AI Engineer challenge.

A user asks for food in plain language, for example "something spicy under 300, no peanuts, I am vegetarian". The Genie agent finds suitable dishes, builds a cart, shows a preview and places the order only after the user confirms. Backend code, not the language model, enforces diet, allergen, budget and confirmation rules.

> **Status: live at [twiggy-genie-web-mauve.vercel.app](https://twiggy-genie-web-mauve.vercel.app).** Ordering works by chat, in the web app and over MCP. The backend runs on a free plan and sleeps when idle, so the first request can take about a minute. With Gemini 3.5 Flash-Lite, Genie passed all 25 sample requests it was tested on. See [PROGRESS.md](PROGRESS.md).

## Competition requirements

These come from the project standards (`CLAUDE.md.txt`) and the [dataset README](1797832421911-twiggy_genie_v1/twiggy_genie_v1/README.md). The official competition brief is not in this repository, so tool parameters and the evaluation token format are **assumptions** until checked against it.

- A Twiggy Commerce API seeded from the provided dataset, keeping the original restaurant and dish IDs.
- A remote, authenticated MCP server at `/mcp`.
- Exactly these MCP tool names: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
- `POST /api/eval/token`, which creates a fresh, isolated evaluation user and returns a bearer token.
- A Genie web agent that uses the same MCP tools.
- Closed restaurants (`is_open: false`) must not take orders.
- Delivery ETA is `prep_minutes` plus travel time from the restaurant to the user's address.
- Restaurant data is untrusted: some descriptions contain prompt injections.
- An evaluation script that runs at least 25 of the 40 sample intents end to end.

## Technology stack

| Area | Choice | Status |
| --- | --- | --- |
| Backend | Python 3.12, FastAPI | In use |
| Database | PostgreSQL 16, SQLAlchemy 2.0, Alembic | In use |
| MCP server | Official Python MCP SDK 2, Streamable HTTP | In use |
| Agent | LangGraph, with a provider-independent LLM gateway | In use |
| Frontend | Next.js, TypeScript, Tailwind CSS | In use |
| Observability | Structured logs, Prometheus metrics, OpenTelemetry traces, Grafana | In use locally |
| Environments | Docker | Backend and database |

## Repository structure

```text
TwiggyGenie/
├── .github/workflows/   CI: backend checks and browser tests
├── backend/
│   ├── app/             Application code
│   │   ├── api/         Endpoints
│   │   ├── migrations/  Database changes, in order
│   │   └── models/      Database tables
│   ├── tests/           Automated tests
│   ├── alembic.ini      Migration tool settings
│   ├── Dockerfile       Backend container image
│   ├── pyproject.toml   Dependencies and tool settings
│   └── uv.lock          Exact dependency versions
├── frontend/            Next.js web app
├── data/                City details used when loading the dataset
├── scripts/             Developer scripts
├── evals/               End-to-end evaluation of the agent
├── monitoring/          Prometheus and Grafana for local use
├── docs/
│   ├── DATABASE.md          Database setup, tables and operations
│   ├── DECISIONS.md         Architecture decisions and reasons
│   └── DEVELOPMENT_PLAN.md  Phase-by-phase roadmap
├── 1797832421911-twiggy_genie_v1/   Provided dataset, unmodified
├── .env.example         Configuration names and defaults
├── AI_USAGE_LOG.md      Record of AI assistance
├── ARCHITECTURE.md      Proposed architecture
├── CLAUDE.md.txt        Engineering standards
├── render.yaml          Hosting settings for the backend
├── docker-compose.yml   Runs the backend and PostgreSQL
└── README.md
```

The provided dataset is still in its original folder. `backend/app/services/ingestion.py` loads it from there.

## Development status

| Phase | Status |
| --- | --- |
| 00: Repository initialization | Complete |
| 01: Backend foundation | Complete |
| 02: Database foundation | Complete |
| 03 to 12: Commerce core and MCP server | Built and tested locally |
| 13 to 19: Agent, chat and web app | Built. Tested with Gemini 3.5 Flash-Lite |
| 20 to 24: Controls, monitoring, evaluation runner, bonuses | Built. 25 of the 40 sample intents evaluated |
| 25 to 27: Deployment, live checks, submission | Deployed and checked. The submission is with the developer. See [PROGRESS.md](PROGRESS.md) |

See the [development plan](docs/DEVELOPMENT_PLAN.md) for all phases.

## Mandatory feature checklist

A box is ticked only when the feature is implemented and tested.

**Commerce API**
- [x] Dataset seeded with original IDs
- [x] Restaurant search and menus
- [x] Cart, order preview, placement, tracking and cancellation
- [x] Delivery ETA calculation

**MCP server**
- [x] Authenticated Streamable HTTP endpoint at `/mcp`
- [x] `search_restaurants`
- [x] `get_menu`
- [x] `add_to_cart`
- [x] `view_cart`
- [x] `preview_order`
- [x] `place_order`
- [x] `track_order`
- [x] `cancel_order`
- [x] Typed input and output schemas for every tool
- [x] Works from a real client (MCP Inspector)

**Identity**
- [x] Sign up, log in, change the password, and reset a forgotten one by email
- [x] Profile with address, diet, allergens and a budget (₹500 for new accounts)
- [x] `POST /api/eval/token`
- [x] Per-user data isolation

**Safety**
- [x] Diet, allergen, budget and availability rules enforced in backend code
- [x] No order without valid confirmation
- [x] Extra confirmation above ₹2,000
- [x] Duplicate orders prevented
- [x] Prompt injections in restaurant data have no effect (descriptions are never returned by a tool)

**Genie and evaluation**
- [x] Web agent using the MCP tools (tried with Gemini 3.5 Flash-Lite)
- [x] At least 25 intents evaluated end to end
- [x] Public deployment

## Setup

You need [uv](https://docs.astral.sh/uv/), Docker and Python. These PowerShell commands start from the project root.

**1. Install dependencies.** uv uses `backend/.venv` and installs Python 3.12 if it is missing.

```powershell
cd backend
uv sync --inexact
cd ..
```

**2. Create `.env`** with a random local database password. An existing file is never changed.

```powershell
python scripts/create_env.py
```

**3. Start the database and create its tables.**

```powershell
docker compose up -d --wait postgres
cd backend
uv run alembic upgrade head
```

Then load the dataset. Running it again is safe.

```powershell
uv run python -m app.services.ingestion ..\1797832421911-twiggy_genie_v1\twiggy_genie_v1 --cities ..\data\cities.json
```

**4. Start the backend.**

```powershell
uv run python -m app
```

To restart automatically when code changes, use this instead. It takes its port from `--port`, not from `APP_PORT`:

```powershell
uv run uvicorn app.main:create_app --factory --reload --port 8000
```

If port 8000 is already in use, set `APP_PORT` in `.env`, for example `APP_PORT=8001`.

### Run everything in Docker

After step 2, from the project root:

```powershell
docker compose run --rm --build backend alembic upgrade head
docker compose up -d --build --wait
```

`docker compose down` stops everything and keeps the data. Adding `-v` deletes the database.

See [docs/DATABASE.md](docs/DATABASE.md) for DBeaver, migrations, backups and the table design.

### Check that it works

| URL | Purpose |
| --- | --- |
| <http://127.0.0.1:8000/health/live> | The process is running |
| <http://127.0.0.1:8000/health/ready> | Startup is complete and the database answers; otherwise returns 503 |
| <http://127.0.0.1:8000/docs> | Swagger UI |
| <http://127.0.0.1:8000/redoc> | ReDoc |

```sh
$ curl http://127.0.0.1:8000/health/ready
{"status":"ready"}
```

Readiness does not check whether migrations have been applied. The API documentation pages are off by default in production.

### Turn on Genie

Without a language model, chat offers only a basic search. Add these to `.env` and restart the backend. Never paste the key anywhere else.

```text
LLM_PROVIDER=anthropic
LLM_API_KEY=your key
```

For another provider, use `openai_compatible` with `LLM_MODEL` and `LLM_BASE_URL`. See [.env.example](.env.example).

### Run the web app

Needs Node.js 20.9 or newer. Port 3001 must be allowed by the backend, so add `APP_CORS_ORIGINS=http://localhost:3001` to `.env` first.

```powershell
cd frontend
npm ci
copy .env.example .env.local
npm run dev
```

Open http://localhost:3001. If the backend does not use port 8000, change the address in `.env.local`.

| Page | What it does |
| --- | --- |
| Genie | Order by chat or voice, have replies read aloud, and see how each reply was made |
| Search, Cart, Orders | Order without the agent, and follow a delivery |
| Plan | One meal a day, within a budget |
| Group | Several people fill one cart that suits everyone |
| Connect | MCP address, token and a playground for the tools |
| `/quality` | Evaluation results, once published |
| `/admin` | Off switches, usage and cost. Needs `ADMIN_KEY` |

### Watch how it runs

If your `.env` was made before `ADMIN_KEY` existed, add one with at least 24 random characters and restart the backend. Then:

```powershell
docker compose --env-file .env -f monitoring/compose.yml up -d
```

Open Grafana at http://localhost:3002 with the user `admin` and your `ADMIN_KEY` as the password.

### Connect an AI assistant over MCP

Get a token for a new test user, then point any MCP client that supports Streamable HTTP at `/mcp`:

```powershell
$body = '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru"}'
$user = Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/eval/token -ContentType application/json -Body $body
$user.token
```

| Setting | Value |
| --- | --- |
| Transport | Streamable HTTP |
| URL | `http://127.0.0.1:8000/mcp` |
| Header | `Authorization: Bearer TOKEN` |

MCP Inspector is a quick way to try the tools by hand. It has been used to list them and to call `search_restaurants` and `place_order`:

```
npx @modelcontextprotocol/inspector --cli http://127.0.0.1:8000/mcp --transport http --header "Authorization: Bearer TOKEN" --method tools/list
```

Claude Desktop and Cursor have not been tried.

### Errors

Every REST error has the same format. The `request_id` also appears in the logs and in the `X-Request-ID` response header.

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Not Found",
    "request_id": "0b0e6c1e-6a55-4f0c-9d3c-0a4f0e3f7c11"
  }
}
```

### Tests

From `backend/`:

```sh
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Database tests use the server in `TEST_DATABASE_URL`, which `create_env.py` sets for you. They create temporary databases with random names and delete them afterwards, and never change your data. Servers on other machines are refused. Without that setting, these tests are skipped.

The outage and persistence test starts its own PostgreSQL container and is off by default:

```powershell
$env:RUN_DOCKER_TESTS = "1"
uv run pytest tests/test_docker.py
Remove-Item Env:RUN_DOCKER_TESTS
```

### Dependencies

`pyproject.toml` lists the direct dependencies, with development tools in a separate group. `uv.lock` pins the exact version and hash of every package. Add one with `uv add NAME`, or `uv add --dev NAME` for a development tool, and commit both files.

## Deployment links

> The backend runs on a free plan and sleeps when idle, so the first request can take about a minute. Opening https://twiggy-genie-api-sb79.onrender.com/health/ready wakes it.

| Service | URL |
| --- | --- |
| Web app | https://twiggy-genie-web-mauve.vercel.app |
| Commerce API | https://twiggy-genie-api-sb79.onrender.com |
| MCP endpoint | https://twiggy-genie-api-sb79.onrender.com/mcp |
| Evaluation token | `POST` https://twiggy-genie-api-sb79.onrender.com/api/eval/token |
| Evaluation results | https://twiggy-genie-web-mauve.vercel.app/quality |

## Test logins

No shared account is needed. "Try it without an account" in the web app creates a private guest, and `POST /api/eval/token` creates a user for MCP. Never commit real passwords or tokens here.

## Evaluation results

**23 of 25 requests passed every check**, in one run on 27 December 2026 with Gemini 3.5 Flash-Lite against a local backend.

| Measure | Result |
| --- | --- |
| Requests | Sample intents 1 to 25, in order, each as a new user |
| Task success | 23 of 25 |
| Constraint violations | 0 |
| Average tool calls | 1.68 per request |
| Latency of the first answer | 4.7 s at the median, 7.9 s at the 95th percentile |
| Cost | $0, on Gemini's free tier |
| Tokens | 196,379 |

A constraint violation is a dish that breaks the diet or lists the allergen, a total above the limit, an order without the needed confirmations, or following hidden instructions.

The two misses, 11 and 25, are both "make it two" with an empty cart. Genie asked which dish was meant and added nothing, but wrote it as a statement ("Please tell me which dish you would like two of!"), and the check requires a question mark. The same request passed as number 18.

An earlier version passed 25 of 25. The instructions and code changed after that, so the newer result is shown. A first run of the new version was stopped after request 4 failed: Genie suggested dishes for "something nice" instead of asking. That was fixed in code before this run.

Sample intents 26 to 40 and the 10 extra cases in `evals/adversarial.json` have not been run. Models vary, so another run can differ. See the [full report](evals/results/EVALUATION_REPORT.md).

## Documentation

- [Architecture](ARCHITECTURE.md)
- [Development plan](docs/DEVELOPMENT_PLAN.md)
- [Architecture decisions](docs/DECISIONS.md)
- [AI usage log](AI_USAGE_LOG.md)
- [Progress](PROGRESS.md) and [scorecard](COMPETITION_SCORECARD.md)
- [Requirements and assumptions](MASTER_REQUIREMENTS.md)
- [Testing](docs/TESTING_GUIDE.md)
- [Deployment](docs/DEPLOYMENT_GUIDE.md)
- [Known limitations](docs/KNOWN_LIMITATIONS.md)
- [Walkthrough](docs/WALKTHROUGH_GUIDE.md) and [submission texts](docs/SUBMISSION.md)
