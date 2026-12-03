"""Compare release behavior for one component/repository pair across two RPAs."""

import argparse
import sys
from pathlib import Path

import yaml


def select(entries, field, value):
    matches = [entry for entry in entries if entry[field] == value]
    if len(matches) != 1:
        raise ValueError(f"expected one {field}={value!r}, found {len(matches)}")
    return matches[0]


def settings(path, component, url):
    doc = yaml.safe_load(path.read_text())
    if doc["kind"] != "ReleasePlanAdmission":
        raise ValueError(f"{path}: not a ReleasePlanAdmission")
    spec = doc["spec"]
    mapping = spec["data"]["mapping"]
    defaults = mapping.get("defaults") or {}
    entry = select(mapping["components"], "name", component)
    repo = select(entry["repositories"], "url", url)
    result = {
        "public": entry.get("public", defaults.get("public", False)),
        "pushSourceContainer": entry.get(
            "pushSourceContainer", defaults.get("pushSourceContainer", True)
        ),
        "policy": spec["policy"],
    }
    # apply-mapping combines tag templates across all three scopes.
    result["tags"] = sorted(
        set(defaults.get("tags") or [])
        | set(entry.get("componentTags") or [])
        | set(repo.get("tags") or [])
    )
    result["timestampFormat"] = (
        entry.get("timestampFormat") or defaults.get("timestampFormat") or "%s"
    )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("component")
    parser.add_argument("old_repo")
    parser.add_argument("approved_repo")
    args = parser.parse_args()
    try:
        old = settings(args.source, args.component, args.old_repo)
        new = settings(args.destination, args.component, args.approved_repo)
    except (OSError, yaml.YAMLError, KeyError, TypeError, ValueError) as exc:
        parser.exit(2, f"Cannot compare RPA mappings: {exc}\n")

    differences = [
        key for key in sorted(old.keys() | new.keys()) if old.get(key) != new.get(key)
    ]
    for key in differences:
        print(f"{key}: {old.get(key, '<absent>')!r} -> {new.get(key, '<absent>')!r}")
    return int(bool(differences))


if __name__ == "__main__":
    sys.exit(main())
