#!/usr/bin/env python3
"""Render and trigger the Slack workflow for a newly created test-plan MR."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit


FIELDS = (
    "mr_title",
    "mr_url",
    "jira_issue_key",
    "jira_issue_url",
    "test_plan_path",
    "app_name",
    "environment",
    "change_reason",
    "destination_label",
)
ALLOWED_WEBHOOK_HOSTS = {"hooks.slack.com", "hooks.slack-gov.com"}
TIMEOUT_SECONDS = 30


class NotificationError(ValueError):
    """A safe-to-report input or delivery error."""


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise NotificationError("payload contains a duplicate field")
        result[key] = value
    return result


def _validate_payload(value: Any) -> dict[str, str]:
    if not isinstance(value, dict) or set(value) != set(FIELDS):
        raise NotificationError("payload fields do not match the required schema")

    payload: dict[str, str] = {}
    for field in FIELDS:
        field_value = value[field]
        if not isinstance(field_value, str) or not field_value.strip():
            raise NotificationError("payload contains an empty or invalid field")
        field_value = field_value.strip()
        if any(
            unicodedata.category(char) == "Cc" or char in "\u2028\u2029"
            for char in field_value
        ):
            raise NotificationError(
                "payload fields must not contain control characters"
            )
        payload[field] = field_value

    if payload["destination_label"] != "framework team":
        raise NotificationError("destination_label must be framework team")
    for field in ("mr_url", "jira_issue_url"):
        _validate_https_url(payload[field], field)

    return payload


def _validate_https_url(value: str, field: str) -> None:
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError:
        raise NotificationError(f"{field} must be a valid HTTPS URL") from None
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or port not in (None, 443)
        or parsed.username is not None
        or parsed.password is not None
        or any(char.isspace() for char in value)
        or any(char in value for char in "<>|")
    ):
        raise NotificationError(f"{field} must be a valid HTTPS URL")


def render_message(payload: dict[str, str]) -> str:
    """Fill the fixed plain-text template; do not compose or paraphrase content."""
    return "\n".join(
        (
            "New UI test plan MR",
            f"MR: {payload['mr_title']} — {payload['mr_url']}",
            f"Jira: {payload['jira_issue_key']} — {payload['jira_issue_url']}",
            f"Plan: {payload['test_plan_path']}",
            f"App / environment: {payload['app_name']} / {payload['environment']}",
            f"Change: {payload['change_reason']}",
            f"Destination: {payload['destination_label']}",
        )
    )


def _webhook_url() -> str:
    value = os.environ.get("SLACK_WEBHOOK_URL", "")
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError:
        raise NotificationError("SLACK_WEBHOOK_URL is missing or invalid") from None
    if (
        parsed.scheme != "https"
        or parsed.hostname not in ALLOWED_WEBHOOK_HOSTS
        or port not in (None, 443)
        or not parsed.path.startswith("/triggers/")
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise NotificationError("SLACK_WEBHOOK_URL is missing or invalid")
    return value


def send_notification(payload: dict[str, str]) -> None:
    _webhook_url()
    mr_path = urlsplit(payload["mr_url"]).path.rstrip("/")
    mr_match = re.fullmatch(r".+/-/merge_requests/([1-9][0-9]*)", mr_path)
    if not mr_match:
        raise NotificationError("mr_url must identify a merge request")

    notification_key = f"{payload['jira_issue_key']}:test-plan-mr:{mr_match.group(1)}"
    workspace_root = Path(__file__).resolve().parents[5]
    helper = workspace_root / ".claude/skills/slack-notify/slack_notify.py"
    if not helper.is_file():
        raise NotificationError("shared Slack notification helper is unavailable")

    env = os.environ.copy()
    env["SLACK_NOTIFY_MODE"] = "immediate"
    try:
        result = subprocess.run(
            [
                sys.executable,
                str(helper),
                notification_key,
                "test_plan_mr",
                render_message(payload),
            ],
            capture_output=True,
            check=False,
            env=env,
            text=True,
            timeout=TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise NotificationError("shared Slack notification helper failed") from None

    if result.returncode != 0:
        raise NotificationError("shared Slack notification helper failed")
    try:
        response = json.loads(result.stdout)
    except json.JSONDecodeError:
        raise NotificationError(
            "shared Slack notification helper returned invalid data"
        ) from None

    if isinstance(response, dict) and response.get("sent") is True:
        return

    reason = response.get("reason", "") if isinstance(response, dict) else ""
    cooldown_prefix = (
        f"Cooldown active — last test_plan_mr for {notification_key} sent "
    )
    if isinstance(reason, str) and reason.startswith(cooldown_prefix):
        return
    if isinstance(reason, str) and re.fullmatch(
        r"Webhook returned HTTP [1-5][0-9]{2}", reason
    ):
        raise NotificationError(f"Slack delivery failed: {reason}")
    if isinstance(reason, str) and re.fullmatch(
        r"Webhook request failed \([A-Za-z]+\)", reason
    ):
        raise NotificationError(f"Slack delivery failed: {reason}")
    if isinstance(reason, str) and reason in {
        "SLACK_WEBHOOK_URL not set",
        "SLACK_WEBHOOK_URL not configured",
    }:
        raise NotificationError("SLACK_WEBHOOK_URL is not configured")
    raise NotificationError("Slack delivery failed; see memory-server logs")


def main() -> int:
    try:
        payload = json.load(sys.stdin, object_pairs_hook=_unique_object)
        send_notification(_validate_payload(payload))
    except (json.JSONDecodeError, UnicodeDecodeError):
        print("Slack notification payload is not valid JSON", file=sys.stderr)
        return 2
    except NotificationError as error:
        print(str(error), file=sys.stderr)
        return 1
    except Exception:
        # Keep unexpected library errors from printing the webhook URL or payload.
        print("Slack notification failed", file=sys.stderr)
        return 1

    print("Slack notification sent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
