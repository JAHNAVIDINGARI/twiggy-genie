# Competition scorecard

This records verified coverage. It is not a prediction of marks. The criteria and points come from the developer's notes, because the official brief is not in this repository.

**Nothing is deployed, so live verification is "No" for every row.**

| Area | Points | Status | Code (in `backend/app/`) | Test evidence (in `backend/tests/`) |
| --- | --- | --- | --- | --- |
| Auth and data model | 10 | Working locally | `services/users.py`, `api/accounts.py`, `models/` | `test_commerce.py`, `test_catalogue.py`, `test_migrations.py` |
| Commerce API | 15 | Working locally | `services/`, `api/commerce.py` | `test_commerce.py`, `test_ingestion.py` |
| MCP server | 20 | Working locally | `mcp_server.py` | `test_commerce.py`, using the official client |
| Agent quality | 20 | Working locally with Gemini 3.5 Flash-Lite | `agent/`, `api/chat.py` | `test_agent.py`, `test_guards.py`, with scripted model answers. `evals/results/` with a real model |
| Guardrails | 15 | Working locally | `services/policy.py`, `services/orders.py`, `agent/guards.py` | `test_commerce.py`, `test_agent.py`, `test_guards.py` |
| Evals | 10 | 25 of 25 sample intents passed. 25 other cases not run | `evals/run.py` (project root) | `evals/results/EVALUATION_REPORT.md` (project root) |
| Engineering | 10 | Working locally. CI has never run | `telemetry.py`, `api/admin.py`, `monitoring/` (project root) | 223 backend tests, 20 browser test runs, `scripts/load_test.py` |
| Live bonus features | +30 | Built. **None live** | `frontend/`, `services/groups.py`, `services/planner.py`, `services/weather.py` | `frontend/tests/app.spec.ts`, `test_platform.py` |

## Known gaps

- **All areas:** not compared with the official brief, and not deployed.
- **Auth:** no password reset or email verification.
- **MCP:** tool parameter names are assumptions.
- **Guardrails:** the server cannot prove that a person approved an order placed by an external AI client.
- **Bonuses:** voice has not been tried with a microphone. Hinglish has not been judged with a real model.
- **Engineering:** no independent security review, and CI has never run on GitHub.

## Verify by hand

1. Follow the setup steps in [README.md](README.md).
2. Get a token from `POST /api/eval/token` and connect an MCP client.
3. As a `veg` user allergic to `peanut`, add a non-veg dish and a peanut dish. Both must be refused.
4. Preview an order, change the cart, then place it with the old confirmation. It must be refused.
5. Order food worth more than ₹2,000. The first placement must ask again.
