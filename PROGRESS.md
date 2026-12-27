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
| 13 to 16: Agent | Built. Tested with scripted answers and with Gemini 3.5 Flash-Lite |
| 17 to 19: Web app, chat and live tracking | Built and tested in Chrome at desktop and phone sizes |
| 20: Reliability controls | Built and tested: rate limits, circuit breaker, basic search when the model is down, and off switches that work without a restart |
| 21: Observability | Built. Metrics, the Grafana dashboard and trace export were each checked locally |
| 22: Evaluations | Runner, 10 extra cases and results page built. Sample intents 1 to 25: 25 of 25 passed with Gemini 3.5 Flash-Lite. Intents 26 to 40 and the extra cases have not been run |
| 23: Quality and security | 223 backend tests, 20 browser test runs, load test, linting and dependency audits. No independent security review |
| 24: Bonus features | Built: live steps, live tracking, voice (not tried with a microphone), preferences, group ordering, weather, meal planner, safety passport, reasons, alternatives, MCP playground, order trust record, evaluation page, working without the model. Hinglish and time of day depend on the model |
| 25: Deployment | Settings and guide written, not tried. CI has never run |
| 26: Live checks | Not started. Needs a deployment |
| 27: Submission | Texts drafted in [docs/SUBMISSION.md](docs/SUBMISSION.md). Links are missing |

## Blocked on the developer

1. **Official brief.** It decides tool parameters, the evaluation token format and the high-value rule.
2. **LLM for the live site.** Gemini's free tier works locally but allows only 15 calls a minute, and one message uses several.
3. **Hosting accounts**, and approval to commit, push and publish.

The deadline is the night of 27 December 2026.

## Next actions

1. Run the remaining 25 cases. On a free tier, use `--parallel 1 --pause 30`.
2. Compare the MCP tools and `/api/eval/token` with the brief, and fix differences.
3. Push, deploy, and test `/mcp` from outside.
4. Fill in the links in [docs/SUBMISSION.md](docs/SUBMISSION.md) and submit.

## Failing tests

None.

## Useful facts

- The local database runs in Docker on port 15432 and has the dataset loaded. `.env` exists, but has no `ADMIN_KEY`, so the admin page is closed until one is added.
- Ports 3000, 8000, 8010 and 8020 are used by other projects on this computer. Browser tests use 8931 to 8933.
- The database `twiggy_e2e` in the same container is only for browser tests.
- In Git Bash, a broken PATH entry stops npm scripts. Use PowerShell.
- Sample intent 6 names "Spice House 7", which does not exist. R007 is "Dosa Junction 7".
