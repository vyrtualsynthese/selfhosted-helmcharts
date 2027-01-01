#!/usr/bin/env python3
"""Lock inactive closed issues and pull requests.

Replaces dessant/lock-threads@v5.0.1 from the old GitHub Actions workflow:
  issue-inactive-days: 30
  pr-inactive-days: 1
  lock reason: none
  comments below are posted before locking.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

API = "https://api.github.com"
ISSUE_INACTIVE_DAYS = 30
PR_INACTIVE_DAYS = 1

ISSUE_COMMENT = (
    "Issue closed and locked due to lack of activity.\n\n"
    "If you encounter this same issue, please open a new issue and refer to "
    "this closed one."
)

PR_COMMENT = (
    "Pull Request closed and locked due to lack of activity.\n\n"
    "If you'd like to build on this closed PR, you can clone it using this "
    "method: https://stackoverflow.com/a/14969986\n\n"
    "Then open a new PR, referencing this closed PR in your message."
)


def request(method, path, token, data=None):
    url = API + path
    body = None if data is None else json.dumps(data).encode()
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    req.add_header("User-Agent", "selfhosted-helmcharts-ci")
    if body is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req) as resp:
            payload = resp.read()
            return json.loads(payload) if payload else None
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        raise RuntimeError(f"{method} {path}: HTTP {exc.code}: {detail}") from exc


def parse_time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def get_closed_items(owner, repo, token):
    items = []
    page = 1
    while True:
        batch = request(
            "GET",
            f"/repos/{owner}/{repo}/issues?state=closed&per_page=100&page={page}"
            "&sort=updated&direction=asc",
            token,
        )
        if not batch:
            break
        items.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return items


def main():
    token = os.environ.get("GITHUB_TOKEN")
    repo_full = os.environ.get("CI_REPO")
    if not token:
        print("GITHUB_TOKEN is not set", file=sys.stderr)
        return 1
    if not repo_full or "/" not in repo_full:
        print("CI_REPO is not set to owner/repo", file=sys.stderr)
        return 1
    owner, repo = repo_full.split("/", 1)
    now = datetime.now(timezone.utc)

    for item in get_closed_items(owner, repo, token):
        if item.get("locked"):
            continue
        is_pr = "pull_request" in item
        number = item["number"]
        kind = "pull request" if is_pr else "issue"
        days = PR_INACTIVE_DAYS if is_pr else ISSUE_INACTIVE_DAYS
        comment = PR_COMMENT if is_pr else ISSUE_COMMENT
        updated_at = parse_time(item["updated_at"])
        if now - updated_at < timedelta(days=days):
            continue

        request(
            "POST",
            f"/repos/{owner}/{repo}/issues/{number}/comments",
            token,
            {"body": comment},
        )
        request(
            "PUT",
            f"/repos/{owner}/{repo}/issues/{number}/lock",
            token,
            {},
        )
        print(f"locked {kind} #{number}")

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001 - surface the API error in CI logs
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)
