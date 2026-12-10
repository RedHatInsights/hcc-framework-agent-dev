# UI Test Agent Slack Notification Plan

## Goal

Notify the UI testing team when the agent creates a **new** merge request for a
reusable test plan in `consoledot/architecture`. The notification should make
the MR easy to review and connect it to the Jira request that prompted the
change.

## Current state

- The UI test workflow creates or updates a test-plan MR, then links it from the
  Jira run report. A deterministic sender handles new-MR notifications.
- `deploy/ui-test-agent/template.yaml` reads `SLACK_WEBHOOK_URL` from the
  dedicated namespace Secret `ui-test-agent-slack`.
- The UI workflow exposes optional `SLACK_WEBHOOK_URL`. A standard-library
  Python sender renders the fixed message and sends it to a Slack Workflow
  Builder webhook trigger; it does not use an LLM to compose the message.
- The UI instance now enables the Slack environment. The webhook itself remains
  deployment configuration and is not stored in this repository. The
  HyperShell UI-test profile remains inert; this implementation targets the
  existing OpenShift template deployment.

## Recommended behavior

Treat successful creation of a new GitLab MR as the notification event. Send
one concise notification after the agent has the MR URL and IID. Do not notify
when no reusable plan change is needed, when MR creation fails, or when the
agent only updates an existing MR. This avoids sending a new-MR alert for every
Jira run that reuses the same open plan MR.

For the first rollout, configure a Slack Workflow Builder workflow with a
“From a webhook” trigger and a Send a message step targeting the framework-team
channel. Define one text variable named `text` and insert it in that message
step. The sender renders the fixed message in code and sends it as `text`, so
the workflow only delivers the provided message; no LLM or Slack app OAuth
flow is involved in the agent.

Store the Workflow Builder trigger URL in Vault path
`insights/creds/konflux/platform-infra`, under field
`TEST_PLAN_SLACK_WEBHOOK_URL`. App Interface syncs it into the dedicated
`ui-test-agent-slack` namespace Secret, and the pod exposes it to the bot as
`SLACK_WEBHOOK_URL`. The trigger URL is a secret and can start the workflow;
never put it in Jira, task memory, logs, or repository files. Do not infer a
team member from the GitLab MR author, which is the bot.

Later, member-based routing can select a separate configured workflow or
destination. Keep destinations in trusted configuration; do not accept
arbitrary channel names from Jira or other task content.

Expose `SLACK_WEBHOOK_URL` to the UI workflow runtime. The sender posts
immediately when called and does not use digest settings. Configure the Slack
workflow's Send a message step to insert its `text` variable. Store the
Workflow Builder trigger URL only in the deployment's secret store.

Persist these named fields in Jira task metadata as `slack_notification_payload`
before sending:

```json
{
  "mr_title": "...",
  "mr_url": "...",
  "jira_issue_key": "...",
  "jira_issue_url": "...",
  "test_plan_path": "...",
  "app_name": "...",
  "environment": "...",
  "change_reason": "...",
  "destination_label": "framework team"
}
```

Use `unknown` for unavailable app or environment values. The sender fills this
fixed template in code using the saved values:

```text
New UI test plan MR
MR: <{mr_url}|{mr_title}>
Jira: <{jira_issue_url}|{jira_issue_key}>
Plan: `{test_plan_path}`
App / environment: {app_name} / {environment}
Change: {change_reason}
Destination: {destination_label}
```

These names are task metadata fields for reproducible retries. Pass the saved
JSON object to
`instance/ui-test-agent/agent/workflows/ui-test/send_plan_mr_notification.py`.
The code validates the schema, fills the template, escapes Slack formatting
characters, and posts the Slack Workflow Builder request body as
`{"text": "<rendered message>"}`. Configure the Workflow Builder trigger with
a custom text variable named `text` and insert it in the Send a message step.
The LLM does not write or format the message text.

Keep the message free of credentials, account identities, customer data, test
data, screenshots, and detailed run findings. The Jira report remains the
source of truth for run results and readiness.

## Workflow and retry handling

1. Check for an existing open MR for the plan as the workflow does today.
2. If the workflow creates a new MR, persist its URL, IID, and the
   `slack_notification_payload` in Jira task metadata. Set
   `last_step=plan_mr_created` before sending Slack.
3. Invoke the deterministic sender with the saved payload and persist
   `slack_notification_status=sent` plus the notified MR IID after success.
4. If sending fails, retain the MR reference and payload, set
   `slack_notification_status=pending` and `last_step=plan_mr_slack_pending`,
   and retry that notification on resume using the saved payload. Resume must
   reuse the existing MR and Jira report rather than creating duplicates or
   changing message values.
5. If Slack is not configured in local development, record the notification
   as skipped and continue. Require the framework-team webhook as a deployment
   gate in environments where notifications are expected.

The webhook send and task-state write cannot be atomic. A process interruption
after Slack accepts a message but before the success marker is saved can cause
a duplicate on retry. The persisted MR IID prevents normal repeated-cycle
duplicates; exact-once delivery would require a durable outbox or a sender with
idempotency support.

## Configuration and rollout

- Provision the framework-team Workflow Builder trigger URL as the
  `TEST_PLAN_SLACK_WEBHOOK_URL` field
  at Vault path `insights/creds/konflux/platform-infra`. App Interface syncs
  it to the dedicated `ui-test-agent-slack` namespace Secret and maps it to
  `SLACK_WEBHOOK_URL` for the bot.
  Never put a webhook URL in checked-in YAML.
- The sender is event-driven and immediate; it does not read digest settings.
- Confirm the proxy permits HTTPS access to Slack before enabling the
  deployment.

## Acceptance criteria for implementation

- Creating a new plan MR sends one message with the MR, Jira, and plan links.
- Every notification uses the configured framework-team destination.
- Updating an existing MR sends no “new MR” message.
- A run with no plan change sends no Slack message.
- Slack failure leaves enough task state to retry without opening another MR or
  duplicating the Jira report.
- Missing Slack configuration is visible in logs/task state and never exposes
  a webhook value.
- The message contains no credentials, test-account identity, customer data,
  or run evidence.

## Deferred work

Routing by framework/UI team member is deferred. Before adding it, determine
which Jira identity represents the human responsible for the plan change and
choose between team-specific webhooks or a shared Slack API integration with
allowlisted channel IDs.
