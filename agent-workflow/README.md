# Local Agent Workflow

This package is a portable adaptation of the local parallel-research mechanism. It preserves the useful parts—atomic local claims, scope-overlap checks, durable checkpoints, content-addressed snapshots, pause/resume, and generation fencing—without importing any personal server paths, accounts, Goldbach CLI wrappers, or private research data.

## Design boundary

- Local-only: the tool makes no network requests.
- Per researcher: one local SQLite database coordinates only agents sharing the same local checkout/filesystem.
- Not cross-member coordination: each person has an independent database and independent research.
- Private state: .agent-local/ contains the database, workspaces, recovery copies, and local results. It is ignored by Git.
- Public storage: final verified outcomes are manually converted to progress/<slug>.md using templates/progress.md; the tool never publishes.

## Requirements

- Python 3.10 or newer.
- Standard library only.
- Run commands from any directory; the script resolves the repository root from its own location.

## Commands

Inspect the local board:

~~~bash
python3 agent-workflow/tools/parallel.py board
~~~

Claim a distinct scope:

~~~bash
python3 agent-workflow/tools/parallel.py claim \
  --agent gpt-session-A \
  --scope analytic-number-theory/window-variance \
  --question "State the exact mathematical question" \
  --goal "State the full target and acceptance criteria" \
  --prior "List the public entries and prior work checked"
~~~

Save a durable checkpoint (TASK and TOKEN come from the claim/resume receipt):

~~~bash
python3 agent-workflow/tools/parallel.py checkpoint "$TASK" \
  --token "$TOKEN" \
  --step "Derived the finite reduction" \
  --finding "Exact identity, assumptions, and remaining gap" \
  --next "Verify the endpoint estimate" \
  --level MATHEMATICAL_ONLY \
  --file proof.lean --file notes.md
~~~

Pause, inspect, resume, and finish:

~~~bash
python3 agent-workflow/tools/parallel.py pause "$TASK" --token "$TOKEN" --reason "Need a later verification pass"
python3 agent-workflow/tools/parallel.py show "$TASK"
python3 agent-workflow/tools/parallel.py history "$TASK"
python3 agent-workflow/tools/parallel.py resume "$TASK" --agent gpt-session-B
python3 agent-workflow/tools/parallel.py finish "$TASK" --token "$TOKEN"
~~~

finish writes a private result snapshot under .agent-local/results/. It does not create or modify a public progress entry.

## Important semantics

- Scope overlap is hierarchical: a/b conflicts with a/b/c.
- Claims use SQLite BEGIN IMMEDIATE; simultaneous overlapping claims on the same local database cannot both succeed.
- ACTIVE and PAUSED tasks reserve their scopes. DONE tasks remain in history; a follow-up must explicitly use --after TASK_ID.
- Checkpoints store SHA-256-addressed file snapshots in SQLite. File paths must be relative to the assigned workspace.
- Each file snapshot is limited to 8 MiB; a checkpoint batch is limited to 32 MiB.
- Resume restores the latest checkpoint into a new generation workspace and rotates the token. The previous generation's token is fenced off.
- The database is not a security boundary between processes running as the same operating-system user. Do not put credentials or secrets in workspaces.
- LOCAL_COMPILE, OFFICIAL_ACCEPTED, and PUBLISHED are evidence labels supplied by the operator, not automatic verification.
- Local DONE never means official ACCEPTED, points awarded, or a public result.

## Public publication

Before adding anything under progress/, follow the publication gate in the root AGENTS.md. The progress map is for closed, publicly verifiable outcomes only—not active tasks, task claims, or research diaries.
