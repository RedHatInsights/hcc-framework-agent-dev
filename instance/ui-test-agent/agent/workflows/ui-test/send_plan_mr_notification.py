#!/usr/bin/env python3
"""Render and send a fixed Slack notification for a newly created test-plan MR."""

from __future__ import annotations

import json
import os
import sys
import unicodedata
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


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
TIMEOUT_SECONDS = 15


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
    if "`" in payload["test_plan_path"]:
        raise NotificationError("test_plan_path contains unsupported formatting")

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


def _escape_slack_text(value: str) -> str:
    # Slack mrkdwn recognizes only these entity escapes.
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def render_message(payload: dict[str, str]) -> str:
    """Fill the fixed message template; do not compose or paraphrase content."""
    return "\n".join(
        (
            "New UI test plan MR",
            f"MR: <{payload['mr_url']}|{_escape_slack_text(payload['mr_title'])}>",
            f"Jira: <{payload['jira_issue_url']}|{_escape_slack_text(payload['jira_issue_key'])}>",
            f"Plan: `{_escape_slack_text(payload['test_plan_path'])}`",
            "App / environment: "
            f"{_escape_slack_text(payload['app_name'])} / "
            f"{_escape_slack_text(payload['environment'])}",
            f"Change: {_escape_slack_text(payload['change_reason'])}",
            f"Destination: {_escape_slack_text(payload['destination_label'])}",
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
        or not parsed.path.startswith("/services/")
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise NotificationError("SLACK_WEBHOOK_URL is missing or invalid")
    return value


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


def send_notification(payload: dict[str, str]) -> None:
    webhook_url = _webhook_url()
    body = json.dumps({"text": render_message(payload)}, ensure_ascii=False).encode(
        "utf-8"
    )
    request = Request(
        webhook_url,
        data=body,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )

    try:
        with build_opener(_NoRedirect).open(
            request, timeout=TIMEOUT_SECONDS
        ) as response:
            if response.status < 200 or response.status >= 300:
                raise NotificationError(
                    f"Slack webhook returned HTTP {response.status}"
                )
    except HTTPError as error:
        raise NotificationError(f"Slack webhook returned HTTP {error.code}") from None
    except (TimeoutError, URLError, OSError):
        # Never include exception details: they can contain the secret webhook URL.
        raise NotificationError("Slack webhook request failed") from None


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
