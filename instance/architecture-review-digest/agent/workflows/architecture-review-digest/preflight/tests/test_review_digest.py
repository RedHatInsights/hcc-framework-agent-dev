"""Tests for the architecture test-plan digest preflight."""

import importlib.util
import io
import json
import unittest
from contextlib import redirect_stderr
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock


SCRIPT = Path(__file__).parents[1] / "00-review-digest.py"
SPEC = importlib.util.spec_from_file_location("review_digest", SCRIPT)
review_digest = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(review_digest)


class ReviewDigestTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 23, 15, 0, tzinfo=UTC)

    def test_filters_to_test_plan_changes_and_formats_approval_state(self):
        merge_requests = [
            {
                "iid": 12,
                "title": "Update service test plan",
                "web_url": "https://gitlab.cee.redhat.com/consoledot/architecture/-/merge_requests/12",
                "created_at": "2026-12-20T12:00:00Z",
                "draft": False,
                "reviewers": [{"username": "reviewer-a"}],
                "head_pipeline": {"status": "success"},
            },
            {
                "iid": 13,
                "title": "Unrelated docs",
                "web_url": "https://example.test/13",
            },
        ]
        responses = {
            f"projects/{review_digest.PROJECT_PATH}/merge_requests?state=opened&scope=all&per_page=100&page=1": merge_requests,
            f"projects/{review_digest.PROJECT_PATH}/merge_requests/12/diffs?per_page=100&page=1": [
                {
                    "old_path": "test-plans/TP-console-old.md",
                    "new_path": "test-plans/TP-console.md",
                },
                {"old_path": "docs/other.md", "new_path": "docs/other.md"},
            ],
            f"projects/{review_digest.PROJECT_PATH}/merge_requests/12/approvals": {
                "approvals_left": 1,
                "approved_by": [],
            },
            f"projects/{review_digest.PROJECT_PATH}/merge_requests/13/diffs?per_page=100&page=1": [
                {"old_path": "README.md", "new_path": "README.md"}
            ],
        }

        items = review_digest.collect_review_items(responses.__getitem__)
        message = review_digest.render_message(items, self.now)

        self.assertEqual([item["iid"] for item in items], [12])
        self.assertIn("test-plans/TP-console.md", message)
        self.assertIn("test-plans/TP-console-old.md", message)
        self.assertIn("1 approval(s) remaining", message)
        self.assertIn("reviewer-a", message)
        self.assertIn("Pipeline: success", message)

    def test_mr_diff_files_are_paginated_and_slack_text_is_escaped(self):
        merge_requests = [
            {
                "iid": 14,
                "title": "Plan update <!channel>",
                "created_at": "2026-12-20T12:00:00Z",
                "reviewers": [{"username": "reviewer<one>"}],
            }
        ]
        first_page = [
            {"old_path": f"docs/file-{index}.md", "new_path": f"docs/file-{index}.md"}
            for index in range(review_digest.PAGE_SIZE)
        ]
        first_page[0] = {"old_path": "test-plans/TP.md", "new_path": "test-plans/TP.md"}
        responses = {
            f"projects/{review_digest.PROJECT_PATH}/merge_requests?state=opened&scope=all&per_page=100&page=1": merge_requests,
            f"projects/{review_digest.PROJECT_PATH}/merge_requests/14/diffs?per_page=100&page=1": first_page,
            f"projects/{review_digest.PROJECT_PATH}/merge_requests/14/diffs?per_page=100&page=2": [],
            f"projects/{review_digest.PROJECT_PATH}/merge_requests/14/approvals": {
                "approved": True
            },
        }

        items = review_digest.collect_review_items(responses.__getitem__)
        message = review_digest.render_message(items, self.now)

        self.assertEqual([item["iid"] for item in items], [14])
        self.assertIn("&lt;!channel&gt;", message)
        self.assertIn("reviewer&lt;one&gt;", message)
        self.assertIn(
            "<https://gitlab.cee.redhat.com/consoledot/architecture/-/merge_requests/14|!14>",
            message,
        )

    def test_sender_posts_the_existing_workflow_builder_text_variable(self):
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value.status = 200

        review_digest.send_message(
            "daily digest",
            webhook_url="https://hooks.slack.com/triggers/example",
            opener=opener,
        )

        request = opener.open.call_args.args[0]
        self.assertEqual(json.loads(request.data), {"text": "daily digest"})

    def test_draft_and_approval_complete_are_both_reported(self):
        self.assertEqual(review_digest._approval_status({"approved": True}), "Approved")
        self.assertEqual(
            review_digest._approval_status({"approvals_left": 0}), "Approvals satisfied"
        )
        self.assertEqual(
            review_digest._approval_status({"approvals_left": 2}),
            "2 approval(s) remaining",
        )
        self.assertEqual(
            review_digest._approval_status({"approvals_required": 0}),
            "No approval required",
        )
        self.assertEqual(
            review_digest._approval_status(None), "Approval status unavailable"
        )

    def test_no_matching_plans_skips_without_sending(self):
        api_responses = {
            f"projects/{review_digest.PROJECT_PATH}/merge_requests?state=opened&scope=all&per_page=100&page=1": [
                {"iid": 1, "title": "Docs", "web_url": "https://example.test/1"}
            ],
            f"projects/{review_digest.PROJECT_PATH}/merge_requests/1/diffs?per_page=100&page=1": [
                {"old_path": "README.md", "new_path": "README.md"}
            ],
        }
        opener = MagicMock()
        with TemporaryDirectory() as temp_dir:
            status, reason = review_digest.run(
                api_get=api_responses.__getitem__,
                now=self.now,
                state_path=Path(temp_dir) / "state.json",
                webhook_url="https://hooks.slack.com/triggers/example",
                opener=opener,
            )

        self.assertEqual(status, "skip")
        self.assertIn("No open architecture merge requests", reason)
        opener.open.assert_not_called()

    def test_same_day_success_marker_prevents_a_second_post(self):
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value.status = 200
        with TemporaryDirectory() as temp_dir:
            state_path = Path(temp_dir) / "state.json"
            api_get = MagicMock(
                side_effect=AssertionError(
                    "API should not be queried after a sent digest"
                )
            )
            state_path.write_text(
                json.dumps(
                    {"sent_digest_key": review_digest.central_digest_key(self.now)}
                )
            )
            status, reason = review_digest.run(
                api_get=api_get,
                now=self.now,
                state_path=state_path,
                webhook_url="https://hooks.slack.com/triggers/example",
                opener=opener,
            )

        self.assertEqual(status, "skip")
        self.assertIn("already sent", reason)
        api_get.assert_not_called()
        opener.open.assert_not_called()

    def test_gitlab_failure_is_observable_and_does_not_send(self):
        opener = MagicMock()
        stderr = io.StringIO()
        with TemporaryDirectory() as temp_dir, redirect_stderr(stderr):
            status, reason = review_digest.run(
                api_get=MagicMock(
                    side_effect=review_digest.GitLabApiError("request failed")
                ),
                now=self.now,
                state_path=Path(temp_dir) / "state.json",
                webhook_url="https://hooks.slack.com/triggers/example",
                opener=opener,
            )

        self.assertEqual(status, "error")
        self.assertIn("GitLab review data unavailable", reason)
        self.assertIn("preflight failed", stderr.getvalue())
        opener.open.assert_not_called()

    def test_slack_failure_does_not_write_success_marker(self):
        merge_requests = [
            {
                "iid": 12,
                "title": "Plan",
                "web_url": "https://example.test/12",
                "created_at": "2026-12-20T12:00:00Z",
            }
        ]
        responses = {
            f"projects/{review_digest.PROJECT_PATH}/merge_requests?state=opened&scope=all&per_page=100&page=1": merge_requests,
            f"projects/{review_digest.PROJECT_PATH}/merge_requests/12/diffs?per_page=100&page=1": [
                {"old_path": "test-plans/TP.md", "new_path": "test-plans/TP.md"}
            ],
            f"projects/{review_digest.PROJECT_PATH}/merge_requests/12/approvals": {
                "approved": True
            },
        }
        opener = MagicMock()
        opener.open.side_effect = OSError("synthetic failure")
        with TemporaryDirectory() as temp_dir:
            state_path = Path(temp_dir) / "state.json"
            status, reason = review_digest.run(
                api_get=responses.__getitem__,
                now=self.now,
                state_path=state_path,
                webhook_url="https://hooks.slack.com/triggers/example",
                opener=opener,
            )
            self.assertFalse(state_path.exists())

        self.assertEqual(status, "error")
        self.assertIn("Slack digest delivery failed", reason)
        self.assertNotIn("synthetic failure", reason)

    def test_digest_key_uses_central_calendar_date(self):
        before_central_midnight = datetime(2026, 12, 23, 5, 30, tzinfo=UTC)
        self.assertEqual(
            review_digest.central_digest_key(before_central_midnight),
            "architecture-test-plan-review:2026-12-22",
        )


if __name__ == "__main__":
    unittest.main()
