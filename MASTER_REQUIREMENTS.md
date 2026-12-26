# Master requirements

Where requirements come from, in order of authority:

1. **The official competition brief.** Not yet available in this repository. It overrides everything below.
2. **The organizer's rules** at https://acciojob.com/aiopen/rules: a repository started after 21 Dec 2026, a live link kept up until 31 January, three lines describing the project, solo work, and a 15 to 20 minute walkthrough. Any AI tools are allowed. Copied or shared code is not.
3. **The dataset README**, in the supplied dataset folder.
4. **The developer's master directive** of 27 Dec 2026: 27 phases, eight official bonus features (A to H) and eight unique features.
5. **The engineering standards** in [CLAUDE.md.txt](CLAUDE.md.txt).

Status of each phase: [PROGRESS.md](PROGRESS.md). Status against scoring: [COMPETITION_SCORECARD.md](COMPETITION_SCORECARD.md).

## Assumptions to check against the brief

| Topic | Current assumption |
| --- | --- |
| `POST /api/eval/token` request | `diet`, `allergens`, `city`, `budget`, all optional, or the same inside `profile` |
| `POST /api/eval/token` response | `token`, also as `access_token`, plus `token_type`, `expires_in`, `user_id`, `profile`, `mcp_url` |
| Tool parameters | `restaurant_id`, `dish_id`, `quantity`, `confirmation_id`, `order_id`, and search filters |
| Prices | Rupees in all inputs and outputs |
| Orders above ₹2,000 | `place_order` returns a second `confirmation_id` that must be used |
| Confirmation lifetime | 5 minutes |
| Cart | One restaurant at a time |
| Cancellation | Allowed until the restaurant starts preparing |
| Order statuses | `PLACED`, `ACCEPTED`, `PREPARING`, `OUT_FOR_DELIVERY`, `DELIVERED`, `CANCELLED` |
