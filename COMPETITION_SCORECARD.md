# Competition scorecard

This records verified coverage. It is not a prediction of marks. The criteria and points come from the developer's notes, because the official brief is not in this repository.

**Nothing is deployed, so live verification is "No" for every row.**

| Area | Points | Status | Code (in `backend/app/`) | Test evidence (in `backend/tests/`) |
| --- | --- | --- | --- | --- |
| Auth and data model | 10 | Working locally | `services/users.py`, `api/accounts.py`, `models/` | `test_commerce.py`, `test_catalogue.py`, `test_migrations.py` |
| Commerce API | 15 | Working locally | `services/`, `api/commerce.py` | `test_commerce.py`, `test_ingestion.py` |
| MCP server | 20 | Working locally | `mcp_server.py` | `test_commerce.py`, using the official client |
| Agent quality | 20 | Built. **Quality unknown: no real model used** | `agent/`, `api/chat.py` | `test_agent.py`, `test_guards.py`, with scripted model answers |
| Guardrails | 15 | Working locally | `services/policy.py`, `services/orders.py`, `agent/guards.py` | `test_commerce.py`, `test_agent.py`, `test_guards.py` |
| Evals | 10 | Runner built. **No results yet** | `evals/run.py` (project root) | |
| Engineering | 10 | Partly done | Whole project | 216 backend tests, 12 browser tests in `frontend/tests/` |
| Live bonus features | +30 | Partly built. **None live** | `frontend/` | `frontend/tests/app.spec.ts` |

## Known gaps

- **All areas:** not compared with the official brief, and not deployed.
- **Auth:** no password reset or email verification.
- **MCP:** tool parameter names are assumptions.
- **Guardrails:** the server cannot prove that a person approved an order placed by an external AI client.
- **Bonuses:** group ordering, weather, meal planner and an evaluation page are not built.
- **Engineering:** no load tests, no security scan beyond dependencies, and CI has never run on GitHub.

## Verify by hand

1. Follow the setup steps in [README.md](README.md).
2. Get a token from `POST /api/eval/token` and connect an MCP client.
3. As a `veg` user allergic to `peanut`, add a non-veg dish and a peanut dish. Both must be refused.
4. Preview an order, change the cart, then place it with the old confirmation. It must be refused.
5. Order food worth more than ₹2,000. The first placement must ask again.
