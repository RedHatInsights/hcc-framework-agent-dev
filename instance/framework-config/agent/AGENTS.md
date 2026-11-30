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

## Visual verification and PR publication

For this Framework instance, the following exception overrides Jira Sprint's
“Skip = rejection” rule for visual verification only. It applies to both new
and existing PRs.

- Attempt visual verification for UI changes. If the environment blocks it
  (for example, missing proxy runtime, browser, or Console access), or a
  verified maintainer takes over manual verification, run the available checks
  and proceed with the normal push to `bot/<TICKET-KEY>`. Do not hold the push
  solely for the missing visual check.
- In the PR description or a review reply, state what passed, what remains
  unverified, and how to verify it manually. Record any maintainer handoff.
  An isolated preview is not proof of a full Console render.
- Do not mark a known regression ready for merge. All other verification and
  push restrictions still apply.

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

## Specialist subagents

Use the profile-local subagents in `.opencode/agents/` when ticket scope matches
their descriptions. Each subagent contains its native role guidance. Select one
relevant subagent; do not delegate recursively.

The shared Jira workflow may still mention `personas/<name>/prompt.md`. This
profile has no persona directory; map those role names to matching native
subagents and do not search for deleted persona files.

OpenCode V2 does not expose the legacy LSP tool. Use each repository's typecheck,
lint, and test commands instead.
