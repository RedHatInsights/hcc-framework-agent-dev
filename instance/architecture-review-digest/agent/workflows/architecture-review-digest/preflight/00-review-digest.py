#!/usr/bin/env python3
"""Post a daily Slack digest of open architecture test-plan merge requests."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo


GITLAB_HOST = "gitlab.cee.redhat.com"
GITLAB_PROJECT = "consoledot/architecture"
PAGE_SIZE = 100
MAX_PAGES = 100
WEBHOOK_HOSTS = {"hooks.slack.com", "hooks.slack-gov.com"}
WEBHOOK_TIMEOUT_SECONDS = 15
CENTRAL_TIME = ZoneInfo("America/Chicago")
PROJECT_PATH = quote(GITLAB_PROJECT, safe="")

STATE_DIR = Path(os.environ.get("BOT_STATE_DIR", "/tmp"))
STATE_FILE = STATE_DIR / "architecture-review-digest-state.json"


class GitLabApiError(RuntimeError):
    """A GitLab API request failed or returned an unusable response."""


class SlackDeliveryError(RuntimeError):
    """A Slack webhook request failed; the exception text never includes its URL."""


def _api_get(route: str) -> Any:
    """Fetch one GitLab API route through glab without exposing credentials."""
    try:
        result = subprocess.run(
            ["glab", "api", route, "--hostname", GITLAB_HOST],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise GitLabApiError(f"glab request failed for {route}") from error

    if result.returncode != 0:
        # Do not include stderr: CLI diagnostics can contain request details.
        raise GitLabApiError(f"glab returned status {result.returncode} for {route}")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise GitLabApiError(f"GitLab returned invalid JSON for {route}") from error


def _list_open_merge_requests(api_get: Callable[[str], Any]) -> list[dict[str, Any]]:
    merge_requests: list[dict[str, Any]] = []
    for page in range(1, MAX_PAGES + 1):
        route = (
            f"projects/{PROJECT_PATH}/merge_requests?state=opened&scope=all"
            f"&per_page={PAGE_SIZE}&page={page}"
        )
        page_items = api_get(route)
        if not isinstance(page_items, list) or any(
            not isinstance(item, dict) for item in page_items
        ):
            raise GitLabApiError("GitLab merge request list was not an array")
        merge_requests.extend(page_items)
        if len(page_items) < PAGE_SIZE:
            return merge_requests
    raise GitLabApiError(
        f"GitLab returned more than {MAX_PAGES * PAGE_SIZE} open merge requests"
    )


def _list_merge_request_diffs(
    api_get: Callable[[str], Any], prefix: str
) -> list[dict[str, Any]]:
    diffs: list[dict[str, Any]] = []
    for page in range(1, MAX_PAGES + 1):
        page_items = api_get(f"{prefix}/diffs?per_page={PAGE_SIZE}&page={page}")
        if not isinstance(page_items, list) or any(
            not isinstance(item, dict) for item in page_items
        ):
            raise GitLabApiError("GitLab merge request diffs response was malformed")
        diffs.extend(page_items)
        if len(page_items) < PAGE_SIZE:
            return diffs
    raise GitLabApiError(
        f"GitLab returned more than {MAX_PAGES * PAGE_SIZE} merge request diffs"
    )


def _test_plan_changes(diffs: list[dict[str, Any]]) -> list[str]:
    paths: set[str] = set()
    for change in diffs:
        old_path = change.get("old_path")
        new_path = change.get("new_path")
        if isinstance(old_path, str) and old_path.startswith("test-plans/"):
            paths.add(old_path)
        if isinstance(new_path, str) and new_path.startswith("test-plans/"):
            paths.add(new_path)
    return sorted(paths)


def _reviewers(merge_request: dict[str, Any]) -> list[str]:
    reviewers = merge_request.get("reviewers")
    if not isinstance(reviewers, list):
        return []
    names = {
        reviewer.get("username") or reviewer.get("name")
        for reviewer in reviewers
        if isinstance(reviewer, dict)
    }
    return sorted(
        name.strip() for name in names if isinstance(name, str) and name.strip()
    )


def _approval_status(approvals: Any) -> str:
    if not isinstance(approvals, dict):
        return "Approval status unavailable"
    if approvals.get("approved") is True:
        return "Approved"

    approvals_left = approvals.get("approvals_left")
    if isinstance(approvals_left, int) and not isinstance(approvals_left, bool):
        if approvals_left == 0:
            return "Approvals satisfied"
        return f"{approvals_left} approval(s) remaining"

    rules = approvals.get("rules")
    if isinstance(rules, list) and rules:
        remaining = 0
        has_requirement = False
        for rule in rules:
            if not isinstance(rule, dict):
                continue
            required = rule.get("approvals_required")
            approved_by = rule.get("approved_by", [])
            if (
                isinstance(required, int)
                and not isinstance(required, bool)
                and required > 0
            ):
                has_requirement = True
                approved_count = (
                    len(approved_by) if isinstance(approved_by, list) else 0
                )
                remaining += max(0, required - approved_count)
        if has_requirement:
            if remaining == 0:
                return "Approvals satisfied"
            return f"{remaining} approval(s) remaining"

    required = approvals.get(
        "approvals_required", approvals.get("approvals_before_merge")
    )
    approved_by = approvals.get("approved_by", [])
    if isinstance(required, int) and not isinstance(required, bool):
        if required <= 0:
            return "No approval required"
        approved_count = len(approved_by) if isinstance(approved_by, list) else 0
        remaining = max(0, required - approved_count)
        return (
            "Approvals satisfied"
            if remaining == 0
            else f"{remaining} approval(s) remaining"
        )
    return "Approval status unavailable"


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (
        parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
    )


def _safe_line(value: Any, default: str = "") -> str:
    if not isinstance(value, str):
        return default
    return " ".join(value.replace("\r", " ").replace("\n", " ").split()) or default


def _slack_text(value: Any, default: str = "") -> str:
    """Escape Slack mrkdwn control characters in GitLab-provided text."""
    return (
        _safe_line(value, default)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _merge_status(merge_request: dict[str, Any]) -> str | None:
    status = merge_request.get("detailed_merge_status") or merge_request.get(
        "merge_status"
    )
    status = _safe_line(status)
    if not status or status in {"mergeable", "can_be_merged"}:
        return None
    return status.replace("_", " ")


def _pipeline_status(merge_request: dict[str, Any]) -> str | None:
    pipeline = merge_request.get("head_pipeline")
    if not isinstance(pipeline, dict):
        return None
    status = _safe_line(pipeline.get("status"))
    return status or None


def collect_review_items(api_get: Callable[[str], Any]) -> list[dict[str, Any]]:
    """Collect open MRs that modify test plans, failing closed on incomplete diffs."""
    merge_requests = _list_open_merge_requests(api_get)
    items: list[dict[str, Any]] = []
    for merge_request in merge_requests:
        iid = merge_request.get("iid")
        if not isinstance(iid, int):
            continue
        prefix = f"projects/{PROJECT_PATH}/merge_requests/{iid}"
        diffs = _list_merge_request_diffs(api_get, prefix)
        paths = _test_plan_changes(diffs)
        if not paths:
            continue

        try:
            approvals = api_get(f"{prefix}/approvals")
        except GitLabApiError as error:
            print(
                f"Approval lookup failed for architecture MR !{iid}: {error}",
                file=sys.stderr,
            )
            approvals = None

        created_at = _parse_timestamp(merge_request.get("created_at"))
        items.append(
            {
                "iid": iid,
                "title": _safe_line(
                    merge_request.get("title"), "Untitled merge request"
                ),
                "url": f"https://{GITLAB_HOST}/consoledot/architecture/-/merge_requests/{iid}",
                "paths": paths,
                "draft": merge_request.get("draft") is True
                or merge_request.get("work_in_progress") is True,
                "reviewers": _reviewers(merge_request),
                "approval_status": _approval_status(approvals),
                "created_at": created_at,
                "merge_status": _merge_status(merge_request),
                "pipeline_status": _pipeline_status(merge_request),
            }
        )
    return sorted(
        items,
        key=lambda item: (
            item["created_at"] or datetime.max.replace(tzinfo=UTC),
            item["iid"],
        ),
    )


def central_digest_key(now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    return f"architecture-test-plan-review:{now.astimezone(CENTRAL_TIME).date().isoformat()}"


def render_message(items: list[dict[str, Any]], now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    now = now.astimezone(UTC)
    digest_date = now.astimezone(CENTRAL_TIME).date().isoformat()
    lines = [
        f"Architecture test-plan reviews — {digest_date}",
        f"Open merge requests affecting test-plans/: {len(items)}",
        "",
    ]

    for item in items:
        title = _slack_text(item["title"], "Untitled merge request")
        lines.append(f"• <{item['url']}|!{item['iid']}> — {title}")
        paths = ", ".join(_slack_text(path) for path in item["paths"])
        lines.append(f"  Plans: {paths}")
        state = "Draft; " if item["draft"] else ""
        state += _slack_text(item["approval_status"])
        lines.append(f"  Review: {state}")
        reviewers = ", ".join(_slack_text(name) for name in item["reviewers"])
        lines.append(f"  Reviewers: {reviewers if reviewers else 'none assigned'}")
        created_at = item["created_at"]
        if created_at:
            age_days = max(0, (now - created_at).days)
            lines.append(f"  Open: {age_days} day(s)")
        if item["pipeline_status"]:
            lines.append(f"  Pipeline: {_slack_text(item['pipeline_status'])}")
        if item["merge_status"]:
            lines.append(f"  Merge status: {_slack_text(item['merge_status'])}")
        lines.append("")
    return "\n".join(lines).rstrip()


def _webhook_url() -> str:
    value = os.environ.get("SLACK_WEBHOOK_URL", "")
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError:
        raise SlackDeliveryError("Slack webhook is missing or invalid") from None
    if (
        parsed.scheme != "https"
        or parsed.hostname not in WEBHOOK_HOSTS
        or port not in (None, 443)
        or not parsed.path.startswith("/triggers/")
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise SlackDeliveryError("Slack webhook is missing or invalid")
    return value


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


def send_message(
    message: str, webhook_url: str | None = None, opener: Any | None = None
) -> None:
    webhook_url = webhook_url or _webhook_url()
    body = json.dumps({"text": message}, ensure_ascii=False).encode("utf-8")
    request = Request(
        webhook_url,
        data=body,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    opener = opener or build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=WEBHOOK_TIMEOUT_SECONDS) as response:
            if response.status < 200 or response.status >= 300:
                raise SlackDeliveryError(
                    f"Slack webhook returned HTTP {response.status}"
                )
    except HTTPError as error:
        raise SlackDeliveryError(f"Slack webhook returned HTTP {error.code}") from None
    except (TimeoutError, URLError, OSError):
        # Never include exception details: they can contain the secret webhook URL.
        raise SlackDeliveryError("Slack webhook request failed") from None


def run(
    api_get: Callable[[str], Any] = _api_get,
    now: datetime | None = None,
    state_path: Path = STATE_FILE,
    webhook_url: str | None = None,
    opener: Any | None = None,
) -> tuple[str, str]:
    """Run one cycle and return the framework preflight status and reason."""
    if now is None:
        now = datetime.now(UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    digest_key = central_digest_key(now)
    try:
        state = json.loads(state_path.read_text()) if state_path.exists() else {}
    except (OSError, json.JSONDecodeError):
        state = {}
    if isinstance(state, dict) and state.get("sent_digest_key") == digest_key:
        return "skip", f"Digest already sent for {digest_key.rsplit(':', 1)[-1]}"

    try:
        items = collect_review_items(api_get)
    except GitLabApiError as error:
        print(f"Architecture review digest preflight failed: {error}", file=sys.stderr)
        return "error", "GitLab review data unavailable; see preflight logs"
    if not items:
        return "skip", "No open architecture merge requests modify test-plans/"

    message = render_message(items, now)
    try:
        send_message(message, webhook_url=webhook_url, opener=opener)
    except SlackDeliveryError as error:
        print(f"Architecture review digest delivery failed: {error}", file=sys.stderr)
        return "error", "Slack digest delivery failed; see preflight logs"

    try:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        temp_file = state_path.with_suffix(".tmp")
        temp_file.write_text(
            json.dumps(
                {
                    "sent_digest_key": digest_key,
                    "sent_at": now.astimezone(UTC).isoformat(),
                }
            )
        )
        temp_file.replace(state_path)
    except OSError as error:
        # Report marker failure so operators know a retry could post again.
        print(
            f"Architecture review digest sent but idempotency marker failed: {type(error).__name__}",
            file=sys.stderr,
        )
        return "skip", "Slack digest sent; idempotency marker could not be stored"

    return (
        "skip",
        f"Posted architecture review digest with {len(items)} merge request(s)",
    )


def main() -> int:
    status, content = run()
    print(json.dumps({"status": status, "content": content}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
