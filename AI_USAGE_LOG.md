# AI usage log

A record of how AI tools were used in this project. Entries state only what actually happened. Developer review is marked "Pending" until the developer updates it.

## Entry template

```text
Date:
Development phase:
AI tool used:
Purpose of assistance:
Changes reviewed by the developer:
Tests performed:
Known limitations:
```

## 2026-12-26: Repository setup

| Field | Details |
| --- | --- |
| Development phase | Before Phase 00 |
| AI tool used | Claude Code (Claude Opus 5.6) |
| Purpose of assistance | Reviewed the project folder, wrote `.gitignore`, and ran the Git setup and first commit as instructed by the developer |
| Changes reviewed by the developer | Pending: developer to record |
| Tests performed | Ignore patterns checked with Git against current files and sample paths. No application tests, as there is no application code |
| Known limitations | The patterns anticipate a stack that is not installed yet |

## 2026-12-26: Repository initialization

| Field | Details |
| --- | --- |
| Development phase | Phase 00 |
| AI tool used | Claude Code (Claude Opus 5.6) |
| Purpose of assistance | Analysed the dataset, created the directory structure, and drafted `README.md`, `ARCHITECTURE.md`, this log, `docs/DEVELOPMENT_PLAN.md`, `docs/DECISIONS.md` and `.env.example` |
| Changes reviewed by the developer | Pending: developer to record |
| Tests performed | AI-run checks of ignore rules, documentation links, empty configuration values and possible secrets. No application tests, as there is no application code |
| Known limitations | The architecture is proposed and unproven. Requirements come from the project standards and dataset README, not the official competition brief. Mermaid diagrams were not rendered |

## 2026-12-26: Backend foundation

| Field | Details |
| --- | --- |
| Development phase | Phase 01 |
| AI tool used | Claude Code (Claude Opus 5.6) |
| Purpose of assistance | Wrote the FastAPI foundation, tests, Docker configuration, CI workflow and documentation. A first version included a database connection. It was replaced after the developer supplied a detailed specification that excludes one |
| Changes reviewed by the developer | Pending: developer to record |
| Tests performed | AI-run: 53 automated tests passed and Ruff checks passed. The app was started with both documented local commands. The Docker image was built and run, including checks for a non-root user, clean shutdown and rejection of debug mode in production |
| Known limitations | The CI workflow has not run on GitHub. Mermaid diagrams were not rendered |

## 2026-12-27: Database foundation

| Field | Details |
| --- | --- |
| Development phase | Phase 02 |
| AI tool used | Claude Code (Claude Opus 5.6) |
| Purpose of assistance | Designed the catalogue tables; wrote the database layer, migration, Docker configuration, tests, `.env` script and documentation |
| Changes reviewed by the developer | Pending: developer to record |
| Tests performed | AI-run: 126 automated tests passed, including all Phase 01 tests, tests against PostgreSQL 16.16, and one that stops, restarts and recreates a real container. Ruff checks passed. Also checked by hand: migrations inside Docker, backup and restore, query plans with 3,000 generated dishes, and local startup |
| Problems found and fixed | The database driver silently dropped fractions of a paisa; the model now rejects them. Database error messages could put row values in logs; they are now hidden |
| Known limitations | CI has not run on GitHub. TLS has not been tested against a real managed database. Mermaid diagrams were not rendered |

## 2026-12-27: Commerce core and MCP server

| Field | Details |
| --- | --- |
| Development phase | Phases 03 to 12 |
| AI tool used | Claude Code (Claude Opus 5.6) |
| Purpose of assistance | Wrote ingestion, accounts, safety policy, search, cart, orders, delivery simulator, REST API, MCP server and tests |
| Changes reviewed by the developer | Pending: developer to record |
| Tests performed | AI-run: 161 automated tests passed. Commerce tests use the full dataset, real HTTP and the official MCP client. The Docker image was also tested over MCP. No known vulnerabilities in dependencies (pip-audit) |
| Problems found and fixed | 430 dishes have spice level 0, although the dataset README says 1 to 5. The database constraint rejected them, so it now allows 0 |
| Outside sources | A web search for the official brief also listed other participants' repositories. None were opened |
| Known limitations | The official brief was not available, so tool parameters and the evaluation token format are assumptions |

## 2026-12-27: Agent, web app and evaluation runner

| Field | Details |
| --- | --- |
| Development phase | Phases 13 to 19, and parts of 22, 23 and 25 |
| AI tool used | Claude Code (Claude Opus 5.6) |
| Purpose of assistance | Wrote the LLM gateway, agent, chat API, web app, evaluation runner, browser tests, CI and guides |
| Changes reviewed by the developer | Pending: developer to record |
| Tests performed | AI-run: 216 backend tests and 12 browser tests passed. No known vulnerabilities in Python or npm dependencies |
| Problems found and fixed | The chat page crashed in new Chrome versions. The profile form could discard a chosen diet while the city list was loading. One test depended on the speed of the computer |
| Known limitations | No real language model has been used. The evaluation was tried only with a scripted stand-in, so there are no quality results |

## 2026-12-27: Controls, monitoring and bonus features

| Field | Details |
| --- | --- |
| Development phase | Phases 20 to 24, and drafts for 27 |
| AI tool used | Claude Code (Claude Opus 5.6) |
| Purpose of assistance | Wrote off switches, admin page, metrics, tracing, group ordering, meal planner, weather, evaluation page, load test, monitoring setup and submission drafts |
| Changes reviewed by the developer | Pending: developer to record |
| Tests performed | AI-run: 223 backend tests, and 10 browser tests at two screen sizes, all passed. Load test with 20 users for 30 seconds, no errors. Prometheus, Grafana, trace export and a live weather request checked by hand. No known vulnerabilities in dependencies |
| Problems found and fixed | A delivery test waited forever after the switch check was added, because it used an incomplete database object |
| Known limitations | No real language model has been used, nothing is deployed, and CI has not run |

## 2026-12-27: First evaluation with a real model

| Field | Details |
| --- | --- |
| Development phase | Phase 22 |
| AI tool used | Claude Code (Claude Opus 5.6). Genie itself used Gemini 3.5 Flash-Lite |
| Purpose of assistance | Set the project up on macOS, connected Gemini, revised Genie's instructions, added `--pause` to the evaluation runner, ran the evaluation and updated the documentation |
| Changes reviewed by the developer | Pending: developer to record |
| Tests performed | AI-run: 25 of 25 sample intents passed. 221 backend tests passed and the Docker test was skipped. One failed because it requires PostgreSQL 16 and this computer used version 14. The project's browser tests were not run |
| Problems found and fixed | Genie chose a dish when several had been offered, repeated searches, and suggested dishes for vague requests. Cases 1, 3 and 4 were used while revising the instructions, before the final run |
| Known limitations | One run with one model. Intents 26 to 40 and the 10 extra cases have not been run. Nothing is deployed |

## 2026-12-27: Password reset, design, output schemas and live links

| Field | Details |
| --- | --- |
| Development phase | Phases 04, 12, 17 to 19, 22 and 25 |
| AI tool used | Claude Code (Claude Opus 5.6). Genie itself used Gemini 3.5 Flash-Lite |
| Purpose of assistance | Added password reset by email, changing the password, a default budget, pop-up messages, buttons to show passwords, a new design, deleting chats, search filters and MCP output schemas. Stopped Genie from repeating its instructions. Added constraint violations and tool calls to the evaluation report. Updated the documentation |
| Changes reviewed by the developer | Pending: developer to record |
| Tests performed | AI-run: 233 backend tests passed and the Docker test was skipped. One failed because it requires PostgreSQL 16 and this computer used version 14. The browser tests passed at desktop and phone sizes. One reset email was delivered. The tools were listed and called with MCP Inspector |
| Problems found and fixed | The tools had no output schemas. Genie once answered with text from its own instructions |
| Known limitations | Intents 26 to 40 and the 10 extra cases have not been run |

## 2026-12-27: Quantities, vague messages and voice

| Field | Details |
| --- | --- |
| Development phase | Phases 17, 18 and 22 |
| AI tool used | Claude Code (Claude Opus 5.6). Genie itself used Gemini 3.5 Flash-Lite |
| Purpose of assistance | Made "make it two" set the total in code, checked prices in replies against the order preview, made Genie always ask when a message is vague, and let Enter send a spoken message. Ran the evaluation again and updated the documentation |
| Changes reviewed by the developer | Pending: developer to record |
| Tests performed | AI-run: 261 backend tests passed and the Docker test was skipped. One failed because it requires PostgreSQL 16 and this computer used version 14. All 34 browser test runs passed, with a simulated microphone. 23 of 25 sample intents passed |
| Problems found and fixed | On the live site, "make it two" once put three portions in the cart while the reply said two. Genie once suggested dishes for "something nice" instead of asking |
| Known limitations | With an empty cart, "make it two" is sometimes answered with a statement instead of a question. Intents 26 to 40 and the 10 extra cases have not been run |
