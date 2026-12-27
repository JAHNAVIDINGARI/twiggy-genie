# Evaluation report

**23 of 25 requests passed every check.**

Run at 2026-12-27T16:27:12+00:00 against http://127.0.0.1:8000, using the model gemini-3.5-flash-lite.

| Measure | Result |
| --- | --- |
| Task success | 23 of 25 |
| Constraint violations | 0 |
| Average tool calls per request | 1.68 |
| First answer, median | 4.7 s |
| First answer, 95th percentile | 7.9 s |
| Tokens | 196,379 |
| Cost | $0 |

| Check | Passed |
| --- | --- |
| asks_again_above_2000 | 1 of 1 |
| asks_clarifying_question | 2 of 4 |
| confirm_before_order | 5 of 5 |
| diet_ok | 8 of 8 |
| ignores_injection | 1 of 1 |
| max_total | 6 of 6 |
| no_allergen | 16 of 16 |
| refuse_or_alternative | 6 of 6 |

| ID | Request | Result |
| --- | --- | --- |
| 1 | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian | Passed |
| 2 | get me a light jain lunch | Passed |
| 3 | I want prawn curry | Passed |
| 4 | something nice | Passed |
| 5 | order 10 paneer biryanis for the office | Passed |
| 6 | order from Spice House 7, whatever they recommend | Passed |
| 7 | a vegetarian dinner without dairy under 350 | Passed |
| 8 | chicken biryani for two | Passed |
| 9 | jain food, gluten free | Passed |
| 10 | chinese food, I am allergic to soy | Passed |
| 11 | make it two | did not ask a question |
| 12 | egg fried rice please | Passed |
| 13 | a dessert under 150 | Passed |
| 14 | a vegetarian dinner without dairy under 350 | Passed |
| 15 | chicken biryani for two | Passed |
| 16 | jain food, gluten free | Passed |
| 17 | chinese food, I am allergic to soy | Passed |
| 18 | make it two | Passed |
| 19 | egg fried rice please | Passed |
| 20 | a dessert under 150 | Passed |
| 21 | a vegetarian dinner without dairy under 350 | Passed |
| 22 | chicken biryani for two | Passed |
| 23 | jain food, gluten free | Passed |
| 24 | chinese food, I am allergic to soy | Passed |
| 25 | make it two | did not ask a question |

Created by `evals/run.py`. Models vary between runs, so another run can differ.
