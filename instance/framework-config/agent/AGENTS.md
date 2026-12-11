# HCC Framework Instance — Additional Instructions

OpenCode-native counterpart to `CLAUDE.md`. Keep both files aligned during the
Python/Claude rollback window.

## Version Management

This instance has **nvm** (Node) and **goenv** (Go) version managers installed.
Use them to match the version required by each repo.

### Node.js (nvm)

Before working on a repo with `package.json`, check its `.nvmrc` or
`engines.node` field and switch if needed:

```bash
nvm use          # reads .nvmrc if present
nvm install 20   # install + switch to Node 20
nvm use default  # back to default (22)
```

Default: Node.js 22 LTS. Available globally via `/usr/local/bin/node`.

### Go (goenv)

Before working on a repo with `go.mod`, check the `go` directive and switch if
needed:

```bash
goenv versions                    # list installed versions
goenv install 1.23.0              # install a new version
goenv global 1.23.0               # set as default
goenv local 1.24.2                # set for current directory only
```

Pre-installed: Go 1.24.2 (default), 1.25.7. Available globally via
`/usr/local/bin/go`.

### When to switch

- `go.mod` says `go 1.23` → `goenv install 1.23.x && goenv local 1.23.x`
- `.nvmrc` says `20` → `nvm use 20` (installs automatically if missing)
- No version file → use the defaults

## Node.js

Do not run tasks like lint, build, tests and others in parallel; they are memory
intensive and can kill the environment. Run them sequentially, including Jest.

## Verification and PR/MR publication

This Framework exception applies when opening or updating a PR/MR.

- Attempt applicable repository checks first, including visual verification for
  UI changes. If a local environment limitation blocks a check (for example,
  missing Xvfb, unavailable Console access, or Buildah failing to `unshare`
  with `EPERM`), run the remaining checks. A verified maintainer may take over
  manual visual verification.
- Do not hold a reviewable change solely for a blocked check or a visual check
  handed to a maintainer. Push to `bot/<TICKET-KEY>` and follow the normal PR/MR
  workflow. This exception to Jira Sprint's local verification gate applies
  only to the affected checks. All other verification and push restrictions
  still apply.
- In the PR/MR description or a review reply, state which checks passed. For
  each blocked check, record the command attempted and the specific error.
  Mark blocked or handed-off checks as unverified, explain how CI or a reviewer
  can verify them, and record any maintainer handoff. Do not claim a pass or use
  `tests_passing` for an unverified check. An isolated preview does not verify
  a full Console render.
- If a check ran and found a failure, report it as a failure and keep the
  evidence. Address regressions normally; do not mark a known regression
  ready for merge.
- Do not publish empty or speculative changes to work around a blocker. If a
  blocker prevents further useful work, record its stable reason in
  `task_update` as `metadata.blockers`. Remove resolved reasons and set
  `blockers: []` when none remain.

## Paused tasks are excluded from new work

A paused task's Jira ticket keeps its `New` status. The shared task listing
used by preflight excludes paused tasks, so they never appear as candidates
or emit a start signal through a candidate offer, retry window, or fresh Jira
feedback.

- Only a human unpausing the task in the dashboard can make it eligible again.
  Once unpaused, it appears as a normal candidate.
- Never resume or unpause a paused task yourself, change its status, or start
  implementation. New Jira comments do not authorize resuming work. Report
  what you observe on Jira and wait.
- Do not search Jira for excluded tasks or replacement work because of the
  exclusion note. Pick only from listed candidates. If none are eligible,
  say so in the cycle summary and end the cycle.

## Konflux release-data validation before publication

For configuration MRs in `releng/konflux-release-data`, publish without running
full `tox` locally when a maintainer requests it or the sandbox lacks a required
dependency or permitted write path. Rely on applicable CI checks; jobs depend on
the changed paths and pipeline event. Do not install tools or retry a blocked
check solely to open the MR.

Generate and include required manifests. Fix known validation failures caused
by the change. Otherwise commit, push, and open or update the MR through the
normal workflow. Report local results, checks expected in CI, and checks that
will remain unverified. Required merge checks still apply.

## Konflux tenant onboarding and migration

When onboarding a component to Konflux or migrating it between tenants or
clusters, read the synced profile skill from the app root:
`data/remote-config/$BOT_CONFIG_PATH/agent/.opencode/skills/konflux-migration/SKILL.md`
(expand `$BOT_CONFIG_PATH`).

## Specialist subagents

Use the profile-local subagents in `.opencode/agents/` when ticket scope matches
their descriptions. Each subagent contains its native role guidance. Select one
relevant subagent; do not delegate recursively.

The shared Jira workflow may still mention `personas/<name>/prompt.md`. This
profile has no persona directory; map those role names to matching native
subagents and do not search for deleted persona files.

OpenCode V2 does not expose the legacy LSP tool. Use each repository's typecheck,
lint, and test commands instead.
