#!/usr/bin/env python3
"""Mark inactive issues and pull requests as stale, and close them later.

Replaces actions/stale@v9 from the old GitHub Actions workflow with the same
settings:
  days-before-stale: 30
  days-before-close: 7
  remove-stale-when-updated: true
  stale-issue-label: stale
  exempt-issue-labels: no-stale, help-wanted
  stale-pr-label: stale
  exempt-pr-labels: no-stale
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

API = "https://api.github.com"
DAYS_BEFORE_STALE = 30
DAYS_BEFORE_CLOSE = 7
STALE_LABEL = "stale"
STALE_LABEL_COLOR = "fef2c0"
STALE_LABEL_DESCRIPTION = "No activity for quite some time."
EXEMPT_ISSUE_LABELS = {"no-stale", "help-wanted"}
EXEMPT_PR_LABELS = {"no-stale"}

STALE_ISSUE_MESSAGE = (
    "There hasn't been any activity on this issue recently, and in order to "
    "prioritize active issues, it will be marked as stale.\n\n"
    "Please make sure to update to the latest version and check if that solves "
    "the issue. Let us know if that works for you by leaving a 👍\n\n"
    "Because this issue is marked as stale, it will be closed and locked in 7 "
    "days if no further activity occurs.\n\n"
    "Thank you for your contributions!"
)

STALE_PR_MESSAGE = (
    "There hasn't been any activity on this pull request recently, and in order "
    "to prioritize active work, it has been marked as stale.\n\n"
    "This PR will be closed and locked in 7 days if no further activity occurs.\n\n"
    "Thank you for your contributions!"
)


def request(method, path, token, data=None, allow_404=False):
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
        if allow_404 and exc.code == 404:
            return None
        detail = exc.read().decode(errors="replace")
        raise RuntimeError(f"{method} {path}: HTTP {exc.code}: {detail}") from exc


def parse_time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def get_open_items(owner, repo, token):
    items = []
    page = 1
    while True:
        batch = request(
            "GET",
            f"/repos/{owner}/{repo}/issues?state=open&per_page=100&page={page}"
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


def get_stale_label_time(owner, repo, number, token):
    """Return when the stale label was last added, if we can find it."""
    latest = None
    page = 1
    while True:
        events = request(
            "GET",
            f"/repos/{owner}/{repo}/issues/{number}/timeline?per_page=100&page={page}",
            token,
        )
        if not events:
            break
        for event in events:
            if (
                event.get("event") == "labeled"
                and (event.get("label") or {}).get("name") == STALE_LABEL
            ):
                latest = event.get("created_at")
        if len(events) < 100:
            break
        page += 1
    return parse_time(latest) if latest else None


def ensure_stale_label(owner, repo, token):
    path = f"/repos/{owner}/{repo}/labels/{urllib.parse.quote(STALE_LABEL, safe='')}"
    if request("GET", path, token, allow_404=True) is None:
        request(
            "POST",
            f"/repos/{owner}/{repo}/labels",
            token,
            {
                "name": STALE_LABEL,
                "color": STALE_LABEL_COLOR,
                "description": STALE_LABEL_DESCRIPTION,
            },
        )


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

    stale_label_checked = False
    for item in get_open_items(owner, repo, token):
        is_pr = "pull_request" in item
        number = item["number"]
        kind = "pull request" if is_pr else "issue"
        labels = {label["name"] for label in item.get("labels", [])}
        exempt = EXEMPT_PR_LABELS if is_pr else EXEMPT_ISSUE_LABELS
        updated_at = parse_time(item["updated_at"])

        if labels & exempt:
            if STALE_LABEL in labels:
                request(
                    "DELETE",
                    f"/repos/{owner}/{repo}/issues/{number}/labels/"
                    f"{urllib.parse.quote(STALE_LABEL, safe='')}",
                    token,
                )
                print(f"removed stale label from exempt {kind} #{number}")
            continue

        if STALE_LABEL in labels:
            stale_at = get_stale_label_time(owner, repo, number, token)
            if stale_at is None:
                stale_at = updated_at
            # Adding the stale label and our own comment bump updated_at by a
            # moment; only a later update counts as new activity.
            if updated_at > stale_at + timedelta(seconds=60):
                request(
                    "DELETE",
                    f"/repos/{owner}/{repo}/issues/{number}/labels/"
                    f"{urllib.parse.quote(STALE_LABEL, safe='')}",
                    token,
                )
                print(f"{kind} #{number} was updated; removed stale label")
                continue
            if now - stale_at >= timedelta(days=DAYS_BEFORE_CLOSE):
                if is_pr:
                    request(
                        "PATCH",
                        f"/repos/{owner}/{repo}/pulls/{number}",
                        token,
                        {"state": "closed"},
                    )
                else:
                    request(
                        "PATCH",
                        f"/repos/{owner}/{repo}/issues/{number}",
                        token,
                        {"state": "closed"},
                    )
                print(f"closed stale {kind} #{number}")
            continue

        if now - updated_at >= timedelta(days=DAYS_BEFORE_STALE):
            if not stale_label_checked:
                ensure_stale_label(owner, repo, token)
                stale_label_checked = True
            request(
                "POST",
                f"/repos/{owner}/{repo}/issues/{number}/labels",
                token,
                {"labels": [STALE_LABEL]},
            )
            request(
                "POST",
                f"/repos/{owner}/{repo}/issues/{number}/comments",
                token,
                {"body": STALE_PR_MESSAGE if is_pr else STALE_ISSUE_MESSAGE},
            )
            print(f"marked {kind} #{number} as stale")

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001 - surface the API error in CI logs
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)
