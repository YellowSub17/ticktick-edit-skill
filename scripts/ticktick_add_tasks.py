#!/usr/bin/env python3
"""Add tasks to TickTick through its Open API.

Setup:
  1. Register an app at the TickTick developer site and complete OAuth to get
     an access token for your own account.
  2. Save the token in a file named API_KEY in the skill's root folder (one
     level above scripts/). That file must stay out of Git. Alternatively,
     export TICKTICK_TOKEN="your-access-token", which takes priority.

Usage:
  python3 ticktick_add_tasks.py tasks.json                  # create tasks
  python3 ticktick_add_tasks.py tasks.json --dry-run        # show what would be sent
  python3 ticktick_add_tasks.py tasks.json --project-id ID  # put tasks in one list

tasks.json is a list of objects. Only "title" is required:
  [
    {
      "title": "Renew passport",
      "due": "2026-12-18 09:00",          # Europe/Stockholm local time
      "priority": "high",                  # none | low | medium | high
      "tags": ["admin"],
      "content": "Check the expiry date on the old passport first."
    }
  ]
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

API_URL = "https://api.ticktick.com/open/v1/task"
LOCAL_TZ = ZoneInfo("Europe/Stockholm")
PRIORITY = {"none": 0, "low": 1, "medium": 3, "high": 5}


SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY_FILE = os.path.join(SKILL_ROOT, "API_KEY")


def load_token():
    """Return the token from TICKTICK_TOKEN, or from the API_KEY file if unset."""
    token = os.environ.get("TICKTICK_TOKEN", "").strip()
    if token:
        return token
    if os.path.isfile(KEY_FILE):
        with open(KEY_FILE, encoding="utf-8") as f:
            return f.read().strip()
    return ""


def due_to_api(value):
    """Convert 'YYYY-MM-DD HH:MM' in Stockholm time to the UTC format the API expects."""
    local = datetime.strptime(value, "%Y-%m-%d %H:%M").replace(tzinfo=LOCAL_TZ)
    utc = local.astimezone(ZoneInfo("UTC"))
    return utc.strftime("%Y-%m-%dT%H:%M:%S+0000")


def build_body(task, project_id):
    body = {
        "title": task["title"],
        "priority": PRIORITY[task.get("priority", "none")],
    }
    if task.get("content"):
        body["content"] = task["content"]
    if task.get("tags"):
        body["tags"] = task["tags"]
    if task.get("due"):
        body["dueDate"] = due_to_api(task["due"])
    if project_id:
        body["projectId"] = project_id
    return body


def create_task(body, token):
    req = urllib.request.Request(
        API_URL,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description="Add tasks to TickTick.")
    parser.add_argument("tasks_file", help="JSON file containing a list of tasks")
    parser.add_argument("--project-id", help="TickTick list ID (defaults to Inbox)")
    parser.add_argument("--dry-run", action="store_true", help="print requests without sending")
    args = parser.parse_args()

    with open(args.tasks_file, encoding="utf-8") as f:
        tasks = json.load(f)

    token = load_token()
    if not args.dry_run and not token:
        sys.exit("No token found. Put it in API_KEY in the skill folder or set TICKTICK_TOKEN (or use --dry-run).")

    failures = 0
    for task in tasks:
        try:
            body = build_body(task, args.project_id)
        except (KeyError, ValueError) as err:
            print(f"SKIP {task.get('title', '?')!r}: {err}")
            failures += 1
            continue

        if args.dry_run:
            print(json.dumps(body, ensure_ascii=False, indent=2))
            continue

        try:
            created = create_task(body, token)
            print(f"OK   {task['title']!r} (id {created.get('id', '?')})")
        except urllib.error.HTTPError as err:
            print(f"FAIL {task['title']!r}: HTTP {err.code} {err.read().decode('utf-8', 'replace')}")
            failures += 1
        except urllib.error.URLError as err:
            print(f"FAIL {task['title']!r}: {err.reason}")
            failures += 1

    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
