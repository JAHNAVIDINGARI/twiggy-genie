# Known limitations

## Not verified

- The product has not been compared with the official brief. See the assumptions in [MASTER_REQUIREMENTS.md](../MASTER_REQUIREMENTS.md).
- Genie has not been tested with a real language model. Quality, speed and cost are unknown.
- Nothing is deployed, and CI has never run on GitHub.
- Voice input has not been tested with a microphone. It works only in browsers with speech recognition, which may send audio to the browser maker.

## Safety

- Allergy checks rely on what restaurants list. They cannot rule out traces or cross-contamination.
- An outside AI client can preview and place an order without asking its user. The server cannot tell. Genie itself cannot do this.
- Allergies mentioned in chat are found by simple patterns as a backup to the model. Unusual wording can be missed. Allergies saved in the profile are always enforced.
- Checking Genie's replies covers prices, IDs and claims that an order was placed. Other mistakes in wording are possible.

## Product

- Payments, restaurants and deliveries are simulated.
- Delivery time uses straight-line distance at 25 km/h and ignores traffic. Users without coordinates are placed at the city centre.
- A cart holds dishes from one restaurant.
- There is no password reset or email verification.

## Technical

- The login token is kept in the browser's local storage, so a script injected into the page could read it.
- The circuit breaker is counted separately in each running copy of the backend.
- Behind Render's proxy, limits per network address trust a header that callers can influence. Limits per user do not.
- Off switches need a restart.
- There are no metrics, dashboards or load tests yet.
