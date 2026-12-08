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
  UI changes. If a local sandbox limitation prevents a check from completing
  (for example, missing Xvfb or Buildah failing to `unshare` with `EPERM`),
  complete the other available checks and publish the reviewable change through
  the normal PR/MR workflow. This overrides Jira Sprint's local verification
  gate only for the affected checks. A verified maintainer can still take
  over manual visual verification.
- In the PR/MR description or a review reply, record each blocked check, the
  command attempted, and the specific error. Mark it unverified and explain
  how CI or a reviewer can validate it. Report checks that actually ran and
  failed as failures, keep their evidence, and address regressions normally.
  Do not claim a pass, use `tests_passing` for unverified checks, or mark a
  known regression ready for merge. An isolated preview does not verify a full
  Console render.
- Do not publish empty or speculative changes to work around a blocker. If a
  blocker prevents further useful work, record its stable reason in
  `task_update` as `metadata.blockers`. Remove resolved reasons and set
  `blockers: []` when none remain.

## Specialist subagents

Use the profile-local subagents in `.opencode/agents/` when ticket scope matches
their descriptions. Each subagent contains its native role guidance. Select one
relevant subagent; do not delegate recursively.

The shared Jira workflow may still mention `personas/<name>/prompt.md`. This
profile has no persona directory; map those role names to matching native
subagents and do not search for deleted persona files.

OpenCode V2 does not expose the legacy LSP tool. Use each repository's typecheck,
lint, and test commands instead.
