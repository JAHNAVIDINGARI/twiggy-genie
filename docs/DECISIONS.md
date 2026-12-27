# Architecture decisions

Each entry records a choice, the reason and its cost. **Accepted** means the project standards require it. **Proposed** means it awaits developer approval. Neither means it has been implemented.

## 001: Use one repository

**Status:** Accepted (set by the Phase 00 brief)

**Decision:** Keep the backend, frontend, evaluations and documentation in one repository.

**Reason:** A change to a tool, its tests and the screen that uses it can be reviewed together.

**Cost:** CI must handle both Python and Node.js.

## 002: Build a modular monolith

**Status:** Accepted

**Decision:** Build one backend codebase with separate modules, not microservices.

**Reason:** Orders need reliable transactions, which are much simpler within one application and database. A small project gains little from running many services.

**Cost:** Modules cannot be scaled independently, and their boundaries must be maintained by review and tests.

## 003: Use PostgreSQL as the source of truth

**Status:** Accepted

**Decision:** Store all durable state in PostgreSQL.

**Reason:** Transactions and uniqueness constraints help prevent duplicate and partly saved orders.

**Cost:** Local development and integration tests need a running database.

## 004: Enforce safety in backend code

**Status:** Accepted

**Decision:** Diet, allergen, budget, availability and confirmation rules run as ordinary code. If required safety information is missing, the action is refused.

**Reason:** A language model can make mistakes or be manipulated. Code can be tested and gives consistent results.

**Cost:** Some acceptable requests may be refused when data is incomplete.

## 005: Share one set of rules between the API and MCP

**Status:** Proposed

**Decision:** The Commerce API and MCP server both call the same domain services.

**Reason:** Two copies of a safety rule would eventually differ.

**Cost:** Domain code must stay independent of HTTP and MCP details.

## 006: Make Genie use the MCP tools

**Status:** Accepted

**Decision:** The agent reaches commerce features only through the MCP tools.

**Reason:** The project requires it, and it gives the agent no privileged route around authentication or safety rules.

**Cost:** Each call has some extra latency.

## 007: Use a transactional outbox

**Status:** Accepted

**Decision:** Save background events in PostgreSQL with the change that caused them, then process them separately.

**Reason:** A crash cannot leave an order saved with its event lost.

**Cost:** Events may be processed more than once, so handlers must tolerate repeats.

## 008: Put LLM providers behind a gateway

**Status:** Accepted

**Decision:** The agent calls models through one internal interface.

**Reason:** Providers can be changed, and timeouts and usage tracking live in one place.

**Cost:** Provider-specific features are harder to use. The interface should stay small and cover only what is needed.

## 009: Keep the provided dataset unmodified

**Status:** Accepted

**Decision:** Never edit the supplied files, including the injected descriptions. Preserve all IDs.

**Reason:** Competition tests rely on the IDs, and the injections are useful security tests.

**Cost:** The application must handle hostile text safely.

## 010: Separate liveness from readiness

**Status:** Accepted, implemented in Phase 01

**Decision:** `/health/live` reports only that the process is running. `/health/ready` reports whether it can serve requests. For now, that means startup has finished.

**Reason:** Restarting the app does not repair a failed dependency. Traffic should pause without restarting healthy processes.

**Cost:** Deployment settings must use the correct endpoint for each purpose.

## 011: Use uv and a lockfile instead of pip-tools

**Status:** Proposed, implemented in Phase 01

**Decision:** Manage Python and dependencies with uv, and commit `uv.lock`.

**Reason:** One tool handles the Python version, virtual environment and pinned hashes. The lockfile covers Windows and Linux, whereas pip-tools normally needs a file per platform.

**Cost:** Developers need to install uv.

## 012: Use pure ASGI middleware

**Status:** Accepted, implemented in Phase 01

**Decision:** Write middleware as plain ASGI classes, not with `BaseHTTPMiddleware`.

**Reason:** Messages pass through unchanged, which suits long streams, and request IDs stay correct across concurrent requests.

**Cost:** The code is more low-level.

## 013: Use standard library logging

**Status:** Proposed, implemented in Phase 01

**Decision:** Use two small formatters: text for development and JSON for test and production.

**Reason:** The need is simple, and libraries already use standard logging.

**Cost:** New log fields must be added to the approved list, which is deliberate.

## 014: Make production safe by default

**Status:** Accepted, implemented in Phase 01

**Decision:** The Docker image runs as production unless told otherwise. Production turns off API documentation, allows no browser origins by default, and refuses to start with debug mode, wildcard origins or non-HTTPS origins.

**Reason:** A forgotten setting should cause a visible failure, not a hidden weakness.

**Cost:** Each deployment must list its frontend origin.

## 015: Keep safety-critical rules in database constraints

**Status:** Accepted, implemented in Phase 02

**Decision:** PostgreSQL rejects invalid prices, ratings, diets, coordinates and links, as well as duplicates.

**Reason:** Application checks can be bypassed by a script, a bug or two requests at once. Constraints cannot.

**Cost:** Changing a rule needs a migration.

## 016: Treat missing allergen information as unknown

**Status:** Accepted, implemented in Phase 02

**Decision:** `allergen_info_complete` defaults to false. An empty allergen list proves nothing unless it is true.

**Reason:** Confusing "not recorded" with "none" could harm someone.

**Cost:** Some safe dishes will be hidden from users with allergies until their data is complete.

## 017: Store money as whole paise

**Status:** Accepted, implemented in Phase 02

**Decision:** Prices are integers in minor units with a currency code. The model rejects fractions, because the database driver would silently drop them.

**Reason:** Floating-point numbers cannot represent many decimal amounts exactly.

**Cost:** Prices must be converted for display.

## 018: Use internal UUIDs alongside original IDs

**Status:** Accepted, implemented in Phase 02

**Decision:** Every row has a UUID. Original IDs such as `R001` are unique within their `source_system`.

**Reason:** Two suppliers may both use `R001`. The competition's IDs still work.

**Cost:** Lookups by original ID must include the source.

## 019: Deactivate instead of deleting

**Status:** Accepted, implemented in Phase 02

**Decision:** Restaurants and dishes have `is_active`, and rows still in use cannot be deleted.

**Reason:** Past orders will need to refer to them.

**Cost:** Queries must filter on `is_active`.

## 020: Run migrations as a separate step

**Status:** Accepted, implemented in Phase 02

**Decision:** The application never creates or changes tables at startup.

**Reason:** Several copies starting together could race, and a failed migration would stop them all.

**Cost:** Deployment has one more step.

## 021: No automatic retry of database writes

**Status:** Accepted

**Decision:** Failed writes are not retried automatically.

**Reason:** If the connection drops during a commit, the write may already have succeeded, so a retry could create a second order. Constraint violations fail every time, so retrying them is pointless.

**Later:** Retry the *whole transaction*, a limited number of times, only for serialization failures (`40001`) and deadlocks (`40P01`). Operations such as placing an order must also have an idempotency key, protected by a unique constraint.

**Cost:** Until then, a brief database problem is visible to the user.

## 022: Ask twice for high-value orders with a second confirmation ID

**Status:** Proposed. The official brief may define this differently.

**Decision:** Above ₹2,000, placing with the first ID returns a second ID instead of an order.

**Reason:** It needs no extra tool parameter, and an automatic retry of the first call cannot place the order.

**Cost:** Clients must handle one extra response.

## 023: Estimate delivery at 25 km/h in a straight line

**Status:** Proposed

**Decision:** ETA is preparation time plus straight-line distance at 25 km/h. Users without coordinates are placed at their city's centre.

**Reason:** The dataset defines ETA this way but gives no speed. The result is repeatable and labelled as an estimate.

**Cost:** It ignores roads and traffic.

## 024: Trust `is_open`, not the clock

**Status:** Proposed

**Decision:** The dataset's `is_open` value decides whether a restaurant takes orders. Opening hours are only displayed.

**Reason:** The dataset README says `is_open: false` must not take orders. Using the clock as well would make tests depend on the time of day.

**Cost:** A restaurant can accept orders outside its displayed hours.

## 025: Hide order placement from the model

**Status:** Proposed

**Decision:** Genie's model cannot see `place_order` or a confirmation ID. A plain yes or the button runs it in code.

**Reason:** A fooled or mistaken model cannot order food.

**Cost:** Replies such as "yes, but make it two" need a new preview.

## 026: Save conversations in our own tables

**Status:** Proposed

**Decision:** Use our own conversation tables, not LangGraph's PostgreSQL checkpointer.

**Reason:** The checkpointer needs a second database driver that does not work with the default event loop on Windows. Our own tables are also easy to show and delete.

**Cost:** A chat turn interrupted by a restart is not resumed. The user sends the message again.

## 027: Two adapters behind one LLM interface

**Status:** Proposed

**Decision:** Use the official SDK for Claude and one small adapter for the OpenAI-compatible format that most other providers offer.

**Reason:** The provider can change through settings.

**Cost:** Features special to one provider are not used.

## 028: Send replies whole, not word by word

**Status:** Proposed

**Decision:** Steps are streamed live, but the reply appears only after it has been checked.

**Reason:** An invented price must not appear and then vanish.

**Cost:** Long replies feel slower.

## 029: Keep off switches in the database

**Status:** Proposed

**Decision:** A part works only if both its setting and its database switch are on. One secret key opens the admin page.

**Reason:** An emergency change must work at once in every running copy.

**Cost:** One small extra query for each protected action. Everyone with the key has the same rights, and changes are not signed by name.

## 030: A group shares its host's cart

**Status:** Proposed

**Decision:** Members add to the host's cart. Every dish must meet the strictest diet and all allergies of the group. Joining or leaving makes existing previews invalid.

**Reason:** The existing safety, preview and order code then also covers groups.

**Cost:** One strict diet limits everybody. Only the host can order.

## 031: Ask for the weather of the city only

**Status:** Proposed

**Decision:** Use Open-Meteo, which needs no key. Send only the city's coordinates, wait 1.5 seconds at most and remember the answer for 15 minutes.

**Reason:** Weather is a small extra. It must not slow a reply or reveal where a user lives.

**Cost:** Less exact in large cities.

## 032: Measure with fixed names only

**Status:** Proposed

**Decision:** Metrics use route patterns, tool names and results as labels. User IDs, dish names and full addresses never appear.

**Reason:** Private data stays out, and the number of time series stays small.

**Cost:** Metrics cannot answer questions about one user. Request IDs in the logs can.

## Decisions still to make

- LLM provider and model
- Hosting platform
