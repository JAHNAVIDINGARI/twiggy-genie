# Competition scorecard

This records verified coverage. It is not a prediction of marks. The criteria and points come from the developer's notes, because the official brief is not in this repository.

Checked on the live site on 27 December 2026: guest sign-in, ordering by chat, live tracking, every page, the eight MCP tools, and refusals of an unsafe dish and a false confirmation. After the second deployment: a password reset email, output schemas, search filters and deleting a chat.

| Area | Points | Status | Code (in `backend/app/`) | Test evidence (in `backend/tests/`) |
| --- | --- | --- | --- | --- |
| Auth and data model | 10 | Live | `services/users.py`, `api/accounts.py`, `models/` | `test_commerce.py`, `test_catalogue.py`, `test_migrations.py` |
| Commerce API | 15 | Live | `services/`, `api/commerce.py` | `test_commerce.py`, `test_ingestion.py` |
| MCP server | 20 | Live | `mcp_server.py` | `test_commerce.py`, using the official client. MCP Inspector by hand |
| Agent quality | 20 | Live, with Gemini 3.5 Flash-Lite | `agent/`, `api/chat.py` | `test_agent.py`, `test_guards.py`, with scripted model answers. `evals/results/` with a real model |
| Guardrails | 15 | Live | `services/policy.py`, `services/orders.py`, `agent/guards.py` | `test_commerce.py`, `test_agent.py`, `test_guards.py` |
| Evals | 10 | 25 of 25 sample intents passed. 25 other cases not run | `evals/run.py` (project root) | `evals/results/EVALUATION_REPORT.md` (project root) |
| Engineering | 10 | Live. CI passes on GitHub | `telemetry.py`, `api/admin.py`, `monitoring/` (project root) | 235 backend tests, 30 browser test runs, `scripts/load_test.py` |
| Live bonus features | +30 | Built and live. Voice not tried | `frontend/`, `services/groups.py`, `services/planner.py`, `services/weather.py` | `frontend/tests/app.spec.ts`, `test_platform.py` |

## Known gaps

- **All areas:** compared with the core requirements M1 to M6, but not with the full official brief.
- **Auth:** no email verification.
- **MCP:** tool parameter names are assumptions.
- **Guardrails:** the server cannot prove that a person approved an order placed by an external AI client.
- **Bonuses:** voice has not been tried with a microphone. Hinglish has not been judged with a real model.
- **Engineering:** no independent security review.

## Verify by hand

1. Follow the setup steps in [README.md](README.md).
2. Get a token from `POST /api/eval/token` and connect an MCP client.
3. As a `veg` user allergic to `peanut`, add a non-veg dish and a peanut dish. Both must be refused.
4. Preview an order, change the cart, then place it with the old confirmation. It must be refused.
5. Order food worth more than ₹2,000. The first placement must ask again.
