#!/usr/bin/env python3
"""Verify that a pull request carries at least one allowed label.

Replaces jesusvasquez333/verify-pr-label-action@v1.4.0 (with reviews
disabled) from the old GitHub Actions workflow. Woodpecker exposes the PR
labels as CI_COMMIT_PULL_REQUEST_LABELS, so no API token is needed here.
"""

import os
import sys

VALID_LABELS = {
    "breaking-change",
    "bugfix",
    "documentation",
    "enhancement",
    "refactor",
    "performance",
    "new-feature",
    "maintenance",
    "ci",
    "dependencies",
}


def main():
    raw = os.environ.get("CI_COMMIT_PULL_REQUEST_LABELS", "")
    labels = [label.strip() for label in raw.split(",") if label.strip()]
    valid = sorted(label for label in labels if label in VALID_LABELS)
    if valid:
        print(f"Pull request contains valid label(s): {', '.join(valid)}")
        return 0
    print(
        "Pull request does not contain a valid label. Add one of: "
        + ", ".join(sorted(VALID_LABELS)),
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
