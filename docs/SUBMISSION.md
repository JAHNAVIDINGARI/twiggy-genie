# Submission

Draft texts. Check them against the official form, and submit only what is true on that day.

## Description, three lines

```text
Twiggy Genie orders food from one chat message, in the web app or from any AI assistant through a secure MCP server with eight tools.
The AI suggests, code decides: diet, allergy, price and confirmation rules run on the server, and the model can never place an order itself.
Every reply shows how it was made, groups share one cart that suits everyone, and ordering still works when the AI is down.
```

## Links

| Item | Value |
| --- | --- |
| Web app | https://twiggy-genie-web-mauve.vercel.app |
| MCP address | https://twiggy-genie-api-sb79.onrender.com/mcp |
| Evaluation token | https://twiggy-genie-api-sb79.onrender.com/api/eval/token (`POST`) |
| Repository | https://github.com/JAHNAVIDINGARI/twiggy-genie |
| Evaluation results | https://twiggy-genie-web-mauve.vercel.app/quality. 23 of 25 sample requests passed with Gemini 3.5 Flash-Lite |

## Declaration

Filled in from the repository's history. Read it before submitting, and correct anything that is not true.

> The first commit of this project is from 26 December 2026. The GitHub repository was created again on 27 December, with its full history.
>
> KALKIVENKATESH2000 helped with this project. Their commits, all from 27 December, cover the first evaluation with Gemini, hosting settings, password reset, a new design, account settings, clearer MCP refusals, and fixes to quantities, vague messages and voice input. Commits made on their computer after 10 PM that day carry my name, because Git there was set to use it.
>
> Claude Code (Claude Opus 5.6) wrote a large part of the code, tests and documents, and ran most of the tests. AI_USAGE_LOG.md records this. The restaurant data was supplied by the organizer. Payments and deliveries are simulated. Known limitations are listed in docs/KNOWN_LIMITATIONS.md.

Add what you did yourself, if it is true: "I personally reviewed …, changed … and tested …". The usage log still marks every developer review as pending, so update it to match.

## Before submitting

- [ ] The brief was read and the assumptions in [MASTER_REQUIREMENTS.md](../MASTER_REQUIREMENTS.md) were checked.
- [ ] The live checks in [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) passed.
- [x] At least 25 requests were evaluated with a real model, and the results were published.
- [ ] The links above open in a private browser window.
- [ ] The evaluator can open the repository.
- [ ] The declaration is complete and true.
- [ ] The app stays online until 31 January.
