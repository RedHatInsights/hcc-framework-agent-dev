# Architecture test-plan review digest

The preflight owns this workflow. It queries GitLab, filters to open merge requests that
change files under `test-plans/`, formats the daily message, and posts through the existing
UI test plan notification webhook. It returns `skip` after posting, when no matching merge
requests exist, or after a prior successful post for the same Central-time date. Do not
re-query GitLab or send another message from an agent session.

The webhook is configured by the deployment as `SLACK_WEBHOOK_URL`; its Workflow Builder
trigger consumes the `text` property. Never print or log the webhook URL or message body on
delivery errors. A delivery failure must leave the daily marker unset so a later scheduled
cycle can retry.
