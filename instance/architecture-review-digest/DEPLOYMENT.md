# Architecture review digest deployment

The scheduled profile runs every day at 9:00 a.m. Central time. Its runtime
needs GitLab API access through the configured `glab` credentials and the
`SLACK_WEBHOOK_URL` environment variable. The preflight sends Workflow Builder
payloads with the existing `text` variable and does not require an agent
session to compose or post the digest.

For Slack, reuse the UI test plan notifier's Vault-backed
`TEST_PLAN_SLACK_WEBHOOK_URL` secret as `SLACK_WEBHOOK_URL` when wiring this
profile. The Workflow Builder trigger must deliver to
`#team-consoledot-experience-services`. The UI test agent deployment notes call
this the framework-team trigger; verify its configured destination before
sharing it. If it targets a different channel, provision a trigger for the
requested channel and map that secret instead. Do not copy the trigger URL into
this repository.

The App Interface deployment maps `ui-test-agent-slack` key
`TEST_PLAN_SLACK_WEBHOOK_URL` to `SLACK_WEBHOOK_URL`, so the test-plan notifier
and digest use the same Workflow Builder trigger. The profile intentionally
contains no webhook value.

The one-post-per-Central-date marker is stored in the running container's
`/tmp` directory (or `BOT_STATE_DIR` if the deployment sets it). This prevents
duplicate posts during repeated preflight cycles in the same container. A pod
restart between cycles clears the marker; a deployment that needs restart-safe
deduplication should provide a durable state location.
