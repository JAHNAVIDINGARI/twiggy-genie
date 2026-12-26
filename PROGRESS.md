# Progress

Last updated: 2026-12-27. Read this first when resuming work.

## Status

| Phase | Status |
| --- | --- |
| 00 to 02: Foundations | Complete |
| 03: Dataset ingestion | Complete. 6 cities, 120 restaurants, 3,000 dishes |
| 04: Authentication and evaluation token | Built and tested. Token format is an assumption |
| 05: Profiles | Built and tested |
| 06: Safety policy | Built and tested |
| 07: Search and menus | Built and tested |
| 08: Cart | Built and tested |
| 09: Preview and confirmation | Built and tested. High-value flow is an assumption |
| 10: Orders | Built and tested |
| 11: Delivery simulator | Built and tested, including several workers, a new process and failing events |
| 12: MCP server | Built and tested with the official client. Tool parameters are assumptions |
| 13 to 16: Agent | Built. Tested with scripted answers, **not with a real model** |
| 17 to 19: Web app, chat and live tracking | Built and tested in Chrome at desktop and phone sizes |
| 20: Reliability controls | Partly: rate limits, circuit breaker, basic search when the model is down, off switches from settings. No admin page or switches without a restart |
| 21: Observability | Partly: structured logs and request IDs only |
| 22: Evaluations | Runner and 10 extra cases built. **No real results yet** |
| 23: Quality and security | Partly: 216 backend tests, 12 browser tests, linting and dependency audits. No load tests or security review |
| 24: Bonus features | Built: live steps, live tracking, voice (not tried with a microphone), saved preferences, safety passport, reasons, alternatives, MCP playground, order trust record. Hinglish and time of day depend on the model. Not built: group ordering, weather, meal planner, evaluation page |
| 25: Deployment | Settings and guide written, not tried. CI has never run |
| 26 to 27: Live checks and submission | Not started. Walkthrough guide drafted |

## Blocked on the developer

1. **Deadline.** The organizer's Rules page says 26 Dec 11:59 PM IST. Its landing page says 27 Dec.
2. **Official brief.** It decides tool parameters, the evaluation token format and the high-value rule.
3. **LLM provider and API key.**
4. **Hosting accounts**, and approval to commit, push and publish.

## Next actions

1. Compare the MCP tools and `/api/eval/token` with the brief, and fix differences.
2. Deploy the backend and database, then test `/mcp` from outside.
3. Add an LLM key, run `evals/run.py`, and improve the prompt from the failures.
4. Add runtime switches, metrics and cost totals.
5. Add the missing bonus features.
6. Prepare the submission.

## Failing tests

None.

## Useful facts

- The local database runs in Docker on port 15432 and has the dataset loaded. `.env` exists.
- Ports 3000, 8000, 8010 and 8020 are used by other projects on this computer. Browser tests use 8931 to 8933.
- The database `twiggy_e2e` in the same container is only for browser tests.
- In Git Bash, a broken PATH entry stops npm scripts. Use PowerShell.
- Sample intent 6 names "Spice House 7", which does not exist. R007 is "Dosa Junction 7".
