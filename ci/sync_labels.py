#!/usr/bin/env python3
"""Sync repository labels from a YAML manifest.

Replaces micnncim/action-label-syncer@v1.3.0 from the old GitHub Actions
workflow. Uses the GitHub REST API and the GITHUB_TOKEN environment variable.
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

import yaml

API = "https://api.github.com"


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


def main():
    manifest_path = sys.argv[1] if len(sys.argv) > 1 else ".github/labels.yml"
    token = os.environ.get("GITHUB_TOKEN")
    repo_full = os.environ.get("CI_REPO")
    if not token:
        print("GITHUB_TOKEN is not set", file=sys.stderr)
        return 1
    if not repo_full or "/" not in repo_full:
        print("CI_REPO is not set to owner/repo", file=sys.stderr)
        return 1
    owner, repo = repo_full.split("/", 1)

    with open(manifest_path, encoding="utf-8") as manifest:
        desired_list = yaml.safe_load(manifest) or []
    desired = {str(item["name"]): item for item in desired_list}

    current = {}
    page = 1
    while True:
        batch = request(
            "GET", f"/repos/{owner}/{repo}/labels?per_page=100&page={page}", token
        )
        if not batch:
            break
        for label in batch:
            current[label["name"]] = label
        if len(batch) < 100:
            break
        page += 1

    for name, label in current.items():
        if name not in desired:
            request(
                "DELETE",
                f"/repos/{owner}/{repo}/labels/{urllib.parse.quote(name, safe='')}",
                token,
            )
            print(f"deleted label {name!r}")

    for name, label in desired.items():
        color = str(label.get("color", "")).lower()
        description = str(label.get("description", "") or "")
        if name not in current:
            request(
                "POST",
                f"/repos/{owner}/{repo}/labels",
                token,
                {"name": name, "color": color, "description": description},
            )
            print(f"created label {name!r}")
            continue
        existing = current[name]
        if (existing.get("color") or "").lower() != color or (
            existing.get("description") or ""
        ) != description:
            request(
                "PATCH",
                f"/repos/{owner}/{repo}/labels/{urllib.parse.quote(name, safe='')}",
                token,
                {"color": color, "description": description},
            )
            print(f"updated label {name!r}")
        else:
            print(f"unchanged label {name!r}")

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001 - surface the API error in CI logs
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)
