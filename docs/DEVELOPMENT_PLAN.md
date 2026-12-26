# Development plan

> Phases after 00 are proposed and may change. Each phase starts only after the developer approves the previous one.

The project now follows the 27 phases of the master directive. Current status is kept in one place: [PROGRESS.md](../PROGRESS.md).

## Why this order

Data and safety rules come first because everything else depends on them. The MCP server follows once the rules are tested, and the agent comes after the tools it needs. This means the agent never has a period where it can order without safeguards.

Deploy the MCP server early, before the bonus features, because remote access is easier to fix before other parts depend on it.

## Rules for every phase

- Write and run tests for each feature, and report actual results.
- Check safety against saved database state, not only responses.
- Update `README.md`, `ARCHITECTURE.md` and `AI_USAGE_LOG.md`.
- Commit only when the developer asks.

## Open tasks

- [ ] Compare the requirements in `README.md` with the official brief.
- [ ] Rename `CLAUDE.md.txt` to `CLAUDE.md`.
- [ ] Decide whether to move the dataset into `data/` before it is loaded.
- [ ] Decide whether to add `.gitattributes` for consistent line endings.
