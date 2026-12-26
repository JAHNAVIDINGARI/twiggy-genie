# Walkthrough guide

For the 15 to 20 minute walkthrough. Read the files named here until you can explain them without this page.

## The product in one minute

Twiggy Genie orders food from a chat message. The language model decides what to search for and how to talk. Ordinary code decides what is safe and what gets ordered. Genie uses the same public MCP server as any other AI assistant, so both follow the same rules.

## Suggested demo

1. Set the profile to vegetarian with a peanut allergy.
2. Ask: "order something spicy under 300 that arrives in 30 minutes".
3. Open "How Genie did this" and show the tools it used.
4. Show the safety passport, then confirm and watch the delivery.
5. Order 10 paneer biryanis to show the second confirmation.
6. Ask for a chicken dish, and show the refusal with alternatives.
7. Open Connect and call a tool directly.

## One message, step by step

1. [api/chat.py](../backend/app/api/chat.py) checks the login and the rate limit.
2. [agent/chat.py](../backend/app/agent/chat.py) saves the message. If it is a plain yes to a pending action, that action runs without the model.
3. [agent/graph.py](../backend/app/agent/graph.py) loops: the model picks tools, code runs them through MCP, and the results go back to the model.
4. [mcp_server.py](../backend/app/mcp_server.py) receives each call and passes it to a service.
5. [services/policy.py](../backend/app/services/policy.py) decides whether a dish is allowed.
6. The reply is checked against the tool results, saved and sent.

## Questions you may be asked

**Why MCP?** Any assistant can use the tools without custom code. Genie is just one client.

**How do you stop the model from ordering by itself?** It never sees the `place_order` tool or the confirmation ID. Only a plain yes or the button triggers the order, and that path does not use the model.

**What if the user says "yes, but add a coke"?** That is not a plain yes. The pending order is withdrawn and the message goes to the model.

**What does a confirmation prove?** That this user previewed this exact cart in the last five minutes. A changed item, price, address or safety result makes it invalid.

**How do you avoid duplicate orders?** The confirmation row is locked and each confirmation can have only one order. Repeating it returns the first order.

**Why two confirmations above ₹2,000?** The first returns a new ID instead of an order, so a repeated request cannot skip the second question.

**Where are diet and allergy rules enforced?** In search, menu, cart, preview and again when placing. All use the same functions.

**What if allergy information is missing?** The dish is blocked. Unknown is never treated as safe.

**How do you handle the prompt injections in the dataset?** Restaurant descriptions are never returned by any tool, so the model never reads them. Even if it did, it could not place an order.

**What if the model invents a price?** The reply is compared with the tool results. The model gets one chance to correct it, and then a plain message replaces it.

**How do you stop endless loops?** At most 12 tool calls, 20 steps, two identical calls and 60 seconds for one message.

**What if the model is down?** Each call has 15 seconds and two retries. After five failures in a row, calls stop for 30 seconds. Meanwhile chat offers a basic search, and ordering still works.

**Why is adding to the cart not retried?** If the answer was lost, trying again could add the dish twice. Reading and placing are safe to repeat.

**Why LangGraph?** The steps and the paths between them are explicit, so the limits and checks have clear places.

**Why not LangGraph's own memory?** Conversations are saved in our own tables, which are easy to show, delete and keep private to one user.

**How is one user's data kept from another?** The user comes from the signed token on every request, never from a tool argument. Another user's order gives "not found".

**What is the outbox?** The next delivery step is saved in the same transaction as the order. A background task picks it up, so a restart loses nothing.

**Why a second database lock option, SKIP LOCKED?** Several copies of the app can take different events without waiting for each other or repeating work.

**How are passwords and tokens stored?** Passwords are hashed with Argon2id. Confirmation IDs are stored only as hashes, except the pending one in Genie's own conversation, which is never sent to the browser or the model.

**How do you measure quality?** The evaluation sends 50 requests as new users and checks the results against the dataset. No model grades another model.

**What would you improve?** See [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md).

**Did you use AI?** Yes. See [AI_USAGE_LOG.md](../AI_USAGE_LOG.md). Say honestly which parts you reviewed and changed.
