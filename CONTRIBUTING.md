# Contributing

Read [AGENTS.md](AGENTS.md) before changing the public progress map.

- **Add a verified result.** Copy [templates/progress.md](templates/progress.md) into a descriptive file under progress/, then add one row to each language table in progress/README.md.
- **Correct an entry.** Keep its claims aligned with the pinned public source and the latest authoritative status.
- **Report an official task.** Require an official ACCEPTED result, an explicitly positive points field, and evidence that the exact frozen task is no longer claimable (for example, proved=true in the current public catalogue or a matching published source in the official repository with no contradictory public status).
- **Report a paper.** Link a stable public version and label it accurately as a preprint, submitted paper, accepted paper, or published paper.
- **Keep private work private.** Do not add active tasks, local DONE tasks, unaccepted proofs, checkpoints, internal notes, raw logs, private source files, local paths, credentials, or another member's research state.
- **No Issues for coordination.** Do not create GitHub Issues or shared task claims. This repository is a public progress map; researchers work independently. Commits or pull requests, when needed, are only for changing the verified public map.

When reporting a result, state its assumptions and link to a paper, theorem, or immutable source commit. If a Lean check is relevant, report the exact public source and the verification level supported by evidence. Numerical observations and proposed proofs must not be described as accepted results.
