"""Replay release regressions from widget-layout without live cluster access."""

import subprocess
import sys
from pathlib import Path

import pytest
import yaml

PROFILE = Path(__file__).resolve().parents[1] / "instance/framework-config/agent"
SKILL = PROFILE / ".opencode/skills/konflux-migration"


def test_config_agent_references_discoverable_migration_skill():
    metadata = yaml.safe_load((SKILL / "SKILL.md").read_text().split("---", 2)[1])
    assert metadata["name"] == SKILL.name
    assert metadata["description"]
    config_agent = (PROFILE / ".opencode/agents/config.md").read_text()
    assert f"`{SKILL.name}`" in config_agent


def manifest(url, policy, visibility):
    component = {"name": "widget", "repositories": [{"url": url, "tags": ["latest"]}]}
    if visibility is not None:
        component["public"] = visibility
    return {
        "kind": "ReleasePlanAdmission",
        "spec": {
            "policy": policy,
            "data": {"mapping": {"components": [{"name": "other"}, component]}},
        },
    }


@pytest.mark.parametrize(
    "before,after,policy,source_defaults,dest_defaults,expected",
    [
        (True, None, "frontend", {}, {}, "public"),
        (True, True, "backend", {}, {}, "policy"),
        (False, False, "frontend", {}, {}, ""),
        (False, True, "frontend", {}, {}, "public"),
        (None, None, "frontend", {"public": True}, {}, "public"),
        (None, False, "frontend", {}, {"public": True}, ""),
    ],
)
def test_release_behavior(
    tmp_path, before, after, policy, source_defaults, dest_defaults, expected
):
    src, dst = tmp_path / "source.yaml", tmp_path / "destination.yaml"
    source = manifest("old/widget", "frontend", before)
    destination = manifest("new/widget", policy, after)
    source["spec"]["data"]["mapping"]["defaults"] = source_defaults
    destination["spec"]["data"]["mapping"]["defaults"] = dest_defaults
    src.write_text(yaml.safe_dump(source))
    dst.write_text(yaml.safe_dump(destination))
    result = subprocess.run(
        [
            sys.executable,
            SKILL / "check_rpa.py",
            src,
            dst,
            "widget",
            "old/widget",
            "new/widget",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == int(bool(expected)), result.stderr
    assert result.stdout.partition(":")[0] == expected


@pytest.mark.parametrize(
    "change,expected",
    [
        ("drop-inherited-tag", "tags"),
        ("change-default-format", "timestampFormat"),
        ("override-format", "timestampFormat"),
        ("redistribute-equivalent-tags", ""),
        ("drop-source-container-default", "pushSourceContainer"),
        ("override-source-container-default", ""),
    ],
)
def test_widget_layout_sc_effective_settings(tmp_path, change, expected):
    src = Path(__file__).parent / "fixtures/widget-layout-sc.yaml"
    doc = yaml.safe_load(src.read_text())
    mapping = doc["spec"]["data"]["mapping"]
    defaults = mapping["defaults"]
    component = mapping["components"][0]
    repo = component["repositories"][0]
    old_url = repo["url"]
    repo["url"] = "new/widget-layout-sc"
    if change == "drop-inherited-tag":
        defaults.pop("tags")
    elif change == "change-default-format":
        defaults["timestampFormat"] = "%s"
    elif change == "override-format":
        component["timestampFormat"] = "%Y"
    elif change == "drop-source-container-default":
        defaults.pop("pushSourceContainer")
    elif change == "override-source-container-default":
        defaults["pushSourceContainer"] = True
        component["pushSourceContainer"] = False
    else:
        component["componentTags"] = defaults.pop("tags")
        repo["tags"] = component["componentTags"].copy()
        component["timestampFormat"] = defaults.pop("timestampFormat")
    dst = tmp_path / "destination.yaml"
    dst.write_text(yaml.safe_dump(doc))
    result = subprocess.run(
        [
            sys.executable,
            SKILL / "check_rpa.py",
            src,
            dst,
            component["name"],
            old_url,
            repo["url"],
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == int(bool(expected)), result.stderr
    assert result.stdout.partition(":")[0] == expected
