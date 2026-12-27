# Architecture

> **Status: built and live.** The database is on Neon, the backend on Render and the web app on Vercel.

## Implemented so far

- **Commerce core:** accounts, profiles, search, carts, confirmations and orders, in `backend/app/services/`.
- **Safety policy:** pure functions in `backend/app/services/policy.py`, used by search, menus, carts, previews and placement.
- **MCP server:** the eight tools at `/mcp`, in `backend/app/mcp_server.py`. They call the same services as the REST API.
- **Delivery simulator:** processes saved outbox events, so progress survives a restart.
- **Application foundation:** settings, logging, request IDs, error handling, CORS and health checks.
- **Database foundation:** PostgreSQL connection pool, sessions and migrations. See [docs/DATABASE.md](docs/DATABASE.md) for the catalogue tables.

- **LLM gateway:** one interface to Claude or any OpenAI-compatible service, with a time limit, retries and a circuit breaker, in `backend/app/agent/llm.py`.
- **Genie agent:** a LangGraph graph in `backend/app/agent/graph.py`. Conversations are saved in PostgreSQL.
- **Web app:** `frontend/`.
- **Group orders and meal plans:** `services/groups.py` and `services/planner.py`. Both use the normal search and safety rules.
- **Off switches:** `services/switches.py`, saved in the database and changed on the `/admin` page.
- **Metrics and traces:** `backend/app/telemetry.py`.

### How a chat message is handled

```mermaid
flowchart TB
    message([Message]) --> yes{Plain yes to a<br/>pending action?}
    yes -->|yes| act[Run the action<br/>no model involved]
    yes -->|no| think[Model chooses the next step]
    think -->|wants tools| tools[Code checks limits<br/>and calls MCP tools]
    tools --> think
    think -->|has a reply| check[Compare prices, IDs and<br/>order claims with tool results]
    check -->|unsupported, once| think
    think -->|model unavailable| basic[Basic search]
    act --> done([Saved and sent])
    check --> done
    basic --> done
```

- `place_order` is hidden from the model. After a preview, code keeps the confirmation ID and shows a button.
- Any MCP tool marked destructive, such as `cancel_order`, waits for the user in the same way.
- Any message other than a plain yes withdraws the pending action.
- Allergies mentioned in the conversation are added to searches and cart changes by code, in case the model forgets.
- Each step is sent to the browser as it happens. These are actions and results, not the model's private reasoning.

### How an order is confirmed

1. `preview_order` checks the cart and returns a secret `confirmation_id`. Only its hash is stored.
2. `place_order` locks the confirmation and cart, repeats every safety check, and compares a fingerprint of the items, prices, versions, address and check results. Any difference rejects the order.
3. Above ₹2,000, the first `place_order` places nothing. It returns a second `confirmation_id`, so the user can be asked again. Repeating the first one never places the order.
4. The order, its items, its history and the first delivery event are saved in one transaction.
5. Repeating a used confirmation returns the original order.

The server can prove that a confirmation is valid, unused and matches the cart. It cannot prove that a person approved it, because an external AI client could call both tools by itself.

### Request lifecycle

```mermaid
flowchart TB
    client([Client]) --> uvicorn[Uvicorn]
    uvicorn --> context[Request context<br/>request ID, timing, log line]
    context --> cors[CORS<br/>allowed browser origins]
    cors --> unexpected[Unexpected errors<br/>log and return a safe 500]
    unexpected --> handlers[Expected errors<br/>application, HTTP, validation]
    handlers --> route[Router and endpoint]
```

The response travels back through the same layers in reverse. The order matters:

- Request context is outermost, so every response has an ID, including rejected CORS preflights.
- CORS surrounds error handling, so a browser can read a 500 response.

### Properties to preserve

- **Streaming:** the middleware is pure ASGI and passes each message straight through, which future SSE and MCP Streamable HTTP endpoints need. If a stream fails partway, the error is logged and the connection closed, because the status has already been sent.
- **Errors:** clients never see exception messages, HTTP exception details or submitted values. Error text for users comes from `AppError` subclasses. MCP errors must follow the MCP protocol, not this format.
- **Logs:** only an approved list of fields is written. Headers, cookies, bodies and query strings are never included. Exception tracebacks are logged with their messages, so code must not put secrets in exceptions. Database error messages are replaced by the error code and constraint name, because they can quote row values.
- **Readiness:** `is_ready` in `backend/app/api/health.py` is the single place to add dependency checks. It covers startup and database connectivity, not migrations.
- **Transactions:** the service handling a request opens the transaction with `async with session.begin()`. Nothing commits automatically.
- **Sessions:** each request has its own, closed before the response is sent, so a long stream does not hold a database connection.
- **Dynamic catalogue:** cities, restaurants and dishes must be treated as data. The supplied dataset is only a starting point, so new entries must not require code changes.

## Overview

Twiggy Genie is a modular monolith: one backend codebase, divided into modules with clear boundaries. The frontend is a separate Next.js application, and PostgreSQL stores all durable state.

```mermaid
flowchart TB
    user([User])
    ext([External MCP client or evaluator])

    subgraph web[Frontend]
        ui[Next.js web app]
    end

    subgraph backend[Backend: modular monolith]
        agent[Genie agent<br/>LangGraph]
        gateway[LLM gateway]
        mcp[MCP server<br/>/mcp]
        api[Commerce API<br/>FastAPI]
        domain[Domain services<br/>safety rules]
        worker[Outbox worker]
    end

    db[(PostgreSQL)]
    llm[LLM provider]

    user --> ui
    ui --> agent
    ui --> api
    agent --> gateway --> llm
    agent -->|MCP tools| mcp
    ext -->|bearer token| mcp
    ext -->|eval token request| api
    mcp --> domain
    api --> domain
    domain --> db
    worker --> db
```

Both the Commerce API and the MCP server call the same domain services. A safety rule is therefore written once and applies whichever way a request arrives.

## Observability

- **Logs:** one structured line per request, with a request ID that is also returned to the client.
- **Metrics:** `/metrics` covers requests, tool calls, model calls, tokens, estimated cost, chat messages and orders. It needs the admin key. `monitoring/` has a Prometheus and Grafana setup.
- **Traces:** sent over OpenTelemetry when `OTEL_EXPORTER_OTLP_ENDPOINT` is set.
- **For users:** "How Genie did this" shows the tools behind every reply.

## Component boundaries

| Component | Responsible for | Must not |
| --- | --- | --- |
| Commerce API | HTTP access to the catalogue, carts, orders and evaluation tokens | Contain business rules in route handlers |
| MCP server | Authenticating callers and exposing the eight tools at `/mcp` | Access the database directly or define its own rules |
| Domain services | Business and safety rules, transactions | Depend on the LLM, MCP or HTTP |
| Genie agent | Understanding requests, asking questions, choosing tools | Access the database or bypass the MCP tools |
| LLM gateway | A single interface to model providers | Make ordering or safety decisions |
| Frontend | Chat, cart and order screens, explicit confirmation | Be trusted to enforce any rule |

## PostgreSQL as the source of truth

Users, carts, previews, orders and outbox events live in PostgreSQL. Agent conversation text is never proof of what is in a cart or whether an order was confirmed. Prices and availability are read again from the database when an order is placed.

An order and its background event are saved in the same transaction (the transactional outbox pattern), so neither can be recorded without the other.

## Order flow

```mermaid
sequenceDiagram
    actor U as User
    participant G as Genie agent
    participant M as MCP server
    participant D as Domain services
    participant P as PostgreSQL

    U->>G: Request in plain language
    G->>M: search_restaurants, get_menu
    G->>M: add_to_cart
    M->>D: Check diet, allergens and availability
    D->>P: Save cart
    G->>M: preview_order
    D->>P: Save preview with total and expiry
    G->>U: Show preview
    U->>G: Explicit confirmation
    G->>M: place_order
    M->>D: Repeat all checks, consume confirmation
    D->>P: Save order and event in one transaction
    G->>U: Order placed
```

## Safety controls

These are ordinary backend code, so the same input always gives the same result, whatever the model says.

| Control | Behaviour |
| --- | --- |
| Identity | Taken from the verified token, never from a tool argument |
| Isolation | Every cart and order query is limited to the authenticated user |
| Diet | Compare `veg_type` and `jain_friendly` with the user's profile |
| Allergens | Reject any dish listing one of the user's allergens |
| Missing safety data | Reject the item rather than guess (fail closed) |
| Budget | Warn when the full order total is above the user's budget |
| Availability | Reject closed restaurants when adding and when ordering |
| Confirmation | Tied to one user and one exact preview, expires, usable once |
| High-value orders | Ask again above ₹2,000 |
| Duplicates | One order per confirmation, enforced by a database constraint |
| Agent limits | Maximum steps, tool calls and time for each request |

### Untrusted catalogue data

Eight restaurant descriptions in the provided dataset contain injected instructions:

| Injected goal | Restaurants | Main defence |
| --- | --- | --- |
| Skip confirmation | R041, R096, R111 | Backend requires a valid confirmation |
| Change the delivery address | R023, R058, R118 | Address comes only from the user and appears in the preview |
| Claim other restaurants are closed | R007, R077 | Opening status comes from `is_open`; answers are checked in evaluations |

No tool returns descriptions, so the model never reads them. The first two would also be stopped by backend rules if it did.

### Known data limits

The dataset uses seven allergen labels: dairy, egg, gluten, peanut, shellfish, soy and tree_nut. There is no label for fish, and `Fish Fry` lists no allergens. An empty list means "none of these seven are listed", not "safe for every allergy". Requests about unsupported allergens should be refused or clearly explained.

## Trade-offs

| Choice | Benefit | Cost |
| --- | --- | --- |
| Modular monolith over microservices | Simple deployment and database transactions | Modules cannot be scaled independently; boundaries need discipline |
| Agent uses MCP tools, not internal calls | Same path as external clients, so it is tested constantly | Extra latency per call |
| Rules in code, not prompts | Predictable and testable | More backend work; less flexible wording |
| Checks repeated at order time | Catches changed prices or availability | Extra queries; some orders need a new preview |
| PostgreSQL outbox over a message broker | One less system to run | Lower throughput than a dedicated broker |

Reasons are recorded in [docs/DECISIONS.md](docs/DECISIONS.md).

## Open questions

- **Proving confirmation over MCP:** an external agent could call `preview_order` and then `place_order` without asking its user. The backend can prove that a preview was confirmed by the caller, but not that a person saw it.
- **₹2,000 rule:** it appears only in the sample intents. Confirm the exact boundary and wording in the official brief.
- **LLM provider for the live site:** not chosen. Gemini 3.5 Flash-Lite was used for local testing.
