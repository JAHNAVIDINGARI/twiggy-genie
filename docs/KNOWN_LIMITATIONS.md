# Known limitations

## Not verified

- The product has not been compared with the official brief. See the assumptions in [MASTER_REQUIREMENTS.md](../MASTER_REQUIREMENTS.md).
- Genie has been evaluated with one model, Gemini 3.5 Flash-Lite, in one run of 25 sample requests. The other 15 samples and the 10 extra cases have not been run.
- The evaluation does not judge wording. In that run Genie once wrote "gluten-free" instead of "no listed gluten", and told users with a soy allergy that Chinese food was unavailable without giving the allergy as the reason.
- Gemini's free tier allows 15 calls a minute. Above that, chat falls back to a basic search.
- Voice input has not been tested with a microphone. It works only in browsers with speech recognition, which may send audio to the browser maker.
- "Read aloud" uses the voices of the browser and device. A Hindi reply needs a Hindi voice, and some voices send the text to their maker. It was tested with a simulated voice only.

## Safety

- Allergy checks rely on what restaurants list. They cannot rule out traces or cross-contamination.
- An outside AI client can preview and place an order without asking its user. The server cannot tell. Genie itself cannot do this.
- Allergies mentioned in chat are found by simple patterns as a backup to the model. Unusual wording can be missed. Allergies saved in the profile are always enforced.
- Checking Genie's replies covers prices, IDs and claims that an order was placed. Other mistakes in wording are possible.

## Product

- Payments, restaurants and deliveries are simulated.
- Delivery time uses straight-line distance at 25 km/h and ignores traffic. Users without coordinates are placed at the city centre.
- A cart holds dishes from one restaurant.
- Password reset emails need a Brevo account. Until its two settings are added, the site says resets are not available. Delivery was tested with one Gmail address. The emails can land in spam.
- New accounts do not have to verify their email address.
- Chats are kept until the user deletes them. Guest chats are never cleaned up automatically. Messages are also sent to the model provider.
- In a group, only the host can order and pay. Bills are not split.
- Joining a group shows everyone the combined diet and allergies. Names are not attached to them, but in a group of two they are easy to guess.
- The meal planner gives each day an equal share of the budget and does not consider nutrition.

## Technical

- On Render's free plan the backend sleeps when idle. The first visit after that is slow, and deliveries pause until it wakes.
- The login token is kept in the browser's local storage, so a script injected into the page could read it.
- The circuit breaker is counted separately in each running copy of the backend.
- Behind Render's proxy, limits per network address trust a header that callers can influence. Limits per user do not.
- Metrics are counted separately in each running copy of the backend. Prometheus must read every copy.
- Search reads every dish in the city for each request, to apply the same safety code everywhere. On a laptop with one process, 20 busy users waited about 1.5 seconds for a search. Larger catalogues would need filtering in SQL first.
- Traces cover requests and the agent's work, but not single database queries.
