# hcc-framework-agent-dev

Custom bot runner instance built on [dev-bot](https://github.com/RedHatInsights/platform-frontend-ai-dev).

## Architecture

Uses dev-bot as a git submodule. The submodule ships `Dockerfile.runner` which builds the full bot image and runs instance-specific customization hooks from this repo.

```
hcc-framework-agent-dev/
├── dev-bot/        # Git submodule (don't modify)
├── setup.sh        # Custom build steps (dnf install, pip install, etc.)
├── instance/       # Extra files COPYed into the image
└── README.md
```

No Dockerfile in this repo — Konflux points at `dev-bot/Dockerfile.runner`.

## Build

```bash
git submodule update --init --recursive
docker build -f dev-bot/Dockerfile.runner -t hcc-framework-agent-dev:local .
```

## Customization

- **setup.sh** — runs as root during build. Install packages, write config, etc.
- **instance/** — files COPYed to `/home/botuser/app/instance/` in the image.

## Verify Chrome components from Rehor

Dispatch the Chrome component workflow on GitHub Actions to test a pushed Chrome
commit before opening or updating a PR. The digest-pinned Linux amd64 image
supplies Node 24, Chrome, Xvfb, and GTK 3. The test container receives no
credentials or host mounts. The UBI runner and Chrome's existing GitHub and
Konflux checks stay unchanged.

After the workflow lands on `master`, use the agent's managed GitHub credential
with access to this repository and **Actions: write** to dispatch. Inspecting
runs and logs requires **Actions: read**. From the Chrome checkout:

```bash
gh workflow run chrome-components.yml -R RedHatInsights/hcc-framework-agent-dev \
  -f chrome_repo=platex-rehor-bot/insights-chrome -f chrome_sha="$(git rev-parse HEAD)"
```

Select `RedHatInsights/insights-chrome` for a commit pushed to upstream. Use the
run ID from the dispatch URL. If no URL is returned, list runs with
`gh run list --workflow chrome-components.yml -R RedHatInsights/hcc-framework-agent-dev`
and match the run by dispatch time and by repository and SHA in its title.

```bash
gh run view RUN_ID -R RedHatInsights/hcc-framework-agent-dev --json status,conclusion,url
# If the run fails:
gh run view RUN_ID -R RedHatInsights/hcc-framework-agent-dev --log-failed
```

Only a completed run with a `success` conclusion counts as passed. If the run
is still pending, keep its ID and check again later. Report the tested SHA, run
URL, and result. If dispatch is denied or the run cannot be found, report
verification as blocked, not passed.

## Updating dev-bot

```bash
cd dev-bot && git pull origin master && cd ..
git add dev-bot
git commit -m "chore: update dev-bot submodule"
```

## Konflux

```yaml
dockerfile: dev-bot/Dockerfile.runner
path-context: .
```
