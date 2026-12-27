# Deployment guide

The project was deployed with these steps on 27 December 2026, using free plans. Steps 1, 3 and 4 need your own accounts. Render does not deploy new commits by itself here: click **Manual Deploy** after merging.

The plan: PostgreSQL on [Neon](https://neon.tech), the backend on [Render](https://render.com), and the web app on [Vercel](https://vercel.com). Any host that runs a Docker image will do for the backend.

## 0. Push the code

Commit and push to a GitHub repository first. Check that `.env` is not included: `git status --ignored` must list it under ignored files.

## 1. Database

1. Create a PostgreSQL 16 database in Singapore or Mumbai.
2. Copy the **direct** connection string, not the pooled one.
3. Change it into this form. Remove everything after `?`.

   ```text
   postgresql+asyncpg://USER:PASSWORD@HOST/DATABASE
   ```

## 2. Create the tables and load the dataset

Run this on your computer. The settings last until you close the window.

```powershell
cd backend
$env:DATABASE_URL = "postgresql+asyncpg://USER:PASSWORD@HOST/DATABASE"
$env:DATABASE_SSL_MODE = "verify-full"
uv run alembic upgrade head
uv run python -m app.services.ingestion ..\1797832421911-twiggy_genie_v1\twiggy_genie_v1 --cities ..\data\cities.json
```

The last command must report 120 restaurants and 3,000 dishes added.

## 3. Backend on Render

1. Choose **New > Blueprint** and select the repository. Render reads [render.yaml](../render.yaml).
2. Enter `DATABASE_URL` and the `LLM_` values from [.env.example](../.env.example). For `APP_CORS_ORIGINS`, enter `https://example.com` for now.
3. Open `https://YOUR-API/health/ready`. It must say `ready`.

The blueprint asks for the free plan, which sleeps when nobody uses it. The first request is then slow and simulated deliveries pause. To avoid this, change `plan` in `render.yaml` to `starter`, which costs money.

## 4. Web app on Vercel

1. Import the repository and set the root directory to `frontend`.
2. Add `NEXT_PUBLIC_API_BASE_URL` with the address of the backend, then deploy.
3. In Render, set `APP_CORS_ORIGINS` to the address of the web app, with no slash at the end.

### Password reset emails (optional)

Emails go through [Brevo](https://www.brevo.com), because Render's free plan blocks the usual mail ports.

1. In Brevo, add a sender address and open the confirmation link Brevo emails to it.
2. Create an API key (not an SMTP key).
3. In Render, set `EMAIL_API_KEY` to the key and `EMAIL_FROM` to the sender address. Set both or neither.
4. Reset the password of a test account. If no email arrives, check spam, then look for "Email was refused" in Render's log. Status 401 can mean that Brevo has not approved the server's IP address yet; it emails the account owner about this.

The link points to the first address in `APP_CORS_ORIGINS`, so keep the web app first.

## 5. Check the live product

- [ ] Open the web app on a phone and use "Try it without an account".
- [ ] Order by chat and watch the order move to Delivered.
- [ ] Connect an outside MCP client to `https://YOUR-API/mcp`. See [README.md](../README.md).
- [ ] Run the evaluation, which costs LLM usage: `uv run python ../evals/run.py --url https://YOUR-API`
- [ ] Set a spending limit with your LLM provider. The link must stay up until 31 January.

## Turning things off in a hurry

Open `/admin` in the web app and enter the `ADMIN_KEY`, which Render creates and shows under Environment. A switch works at once in every running copy, with no restart. The same page shows messages, tokens, estimated cost and orders for the last 24 hours.

If the page does not open, set `AGENT_ENABLED`, `MCP_WRITES_ENABLED`, `ORDER_PLACEMENT_ENABLED` or `EVAL_TOKEN_ENABLED` to `false` in Render and let it restart. A setting that is off cannot be switched on from the page.

## Monitoring

`/metrics` gives Prometheus numbers and needs the `ADMIN_KEY` as a bearer token. [monitoring/compose.yml](../monitoring/compose.yml) starts Prometheus and Grafana for a backend on your own computer. Set `OTEL_EXPORTER_OTLP_ENDPOINT` to send traces to an OpenTelemetry collector.

## Going back

Render and Vercel can both redeploy an earlier version. Database migrations are not undone by that.
