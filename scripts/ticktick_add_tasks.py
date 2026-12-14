#!/usr/bin/env python3
"""Add tasks to TickTick through its Open API.

Setup:
  1. Register an app at the TickTick developer site and complete OAuth to get
     an access token for your own account.
  2. Save the token in a file named API_KEY in the skill's root folder (one
     level above scripts/). That file must stay out of Git. Alternatively,
     export TICKTICK_TOKEN="your-access-token", which takes priority.

Usage:
  python3 ticktick_add_tasks.py tasks.json                  # create tasks from a file
  python3 ticktick_add_tasks.py < tasks.json                # or read the JSON from standard input
  python3 ticktick_add_tasks.py --dry-run < tasks.json      # show what would be sent
  python3 ticktick_add_tasks.py --project-id ID < tasks.json  # default list for tasks without "list"

Pasting the JSON inline with a heredoc avoids saving a file:
  python3 ticktick_add_tasks.py <<'EOF'
  [{"title": "Sugar", "list": "Shopping", "section": "General"}]
  EOF

tasks.json is a list of objects. Only "title" is required:
  [
    {
      "title": "Write paper",
      "list": "Work",                      # list name, matched loosely (emoji and case ignored)
      "section": "Spidrion",               # section name inside that list
      "due": "2026-12-18 09:00",          # Europe/Stockholm local time
      "priority": "high",                  # none | low | medium | high
      "tags": ["admin"],
      "content": "Optional note."
    }
  ]

Placement rules:
- A task with "list" goes to that list if it exists. A close name (for example
  "work" for "🩻Work") is enough.
- If the list doesn't exist, the task goes to Inbox.
- Inside the list, "section" goes to the matching section. Close spellings
  (for example "spidroin" for "Spidrion") count. Otherwise, or if "section" is
  missing, the task goes to "General".
- A task without "list" goes to --project-id, or to Inbox.
"""
import argparse
import difflib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

API_BASE = "https://api.ticktick.com/open/v1"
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


def api(method, path, token, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Authorization": f"Bearer {token}"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(API_BASE + path, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def normalise(name):
    """Lowercase and keep only letters and digits, so emoji and punctuation don't matter."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


def find_by_name(items, name, kind):
    """Find one item whose name matches. Exact match first, then a unique partial match."""
    wanted = normalise(name)
    exact = [i for i in items if normalise(i.get("name", "")) == wanted]
    if len(exact) == 1:
        return exact[0]
    partial = [i for i in items if wanted and wanted in normalise(i.get("name", ""))]
    if len(partial) == 1:
        return partial[0]
    names = ", ".join(f"'{i.get('name', '')}'" for i in items) or "none"
    if not exact and not partial:
        raise ValueError(f"no {kind} called '{name}'. Available: {names}")
    raise ValueError(f"'{name}' matches several {kind}s. Be more specific. Available: {names}")


GENERAL = "General"


def exact_match(items, name):
    """Return the one item whose name matches exactly (ignoring case, emoji and punctuation), else None."""
    wanted = normalise(name)
    matches = [i for i in items if normalise(i.get("name", "")) == wanted]
    return matches[0] if len(matches) == 1 else None


class Resolver:
    """Looks up list and section IDs once per run, so each name costs one request."""

    def __init__(self, token):
        self.token = token
        self._projects = None
        self._columns = {}

    def project_id(self, list_name):
        """List ID, or None if no list matches (or several match)."""
        if self._projects is None:
            self._projects = api("GET", "/project", self.token)
        try:
            return find_by_name(self._projects, list_name, "list")["id"]
        except ValueError:
            return None

    def columns(self, project_id):
        if project_id not in self._columns:
            data = api("GET", f"/project/{project_id}/data", self.token)
            self._columns[project_id] = data.get("columns") or []
        return self._columns[project_id]

    def section_id(self, project_id, section_name):
        """Section ID for an exact match, or for a close match such as spidroin/spidrion. Otherwise None."""
        columns = self.columns(project_id)
        match = exact_match(columns, section_name)
        if match:
            return match["id"]
        by_name = {normalise(c.get("name", "")): c["id"] for c in columns}
        close = difflib.get_close_matches(normalise(section_name), list(by_name), n=1, cutoff=0.75)
        return by_name[close[0]] if close else None

    def general_id(self, project_id):
        """ID of the General section, or None if the list doesn't have one."""
        match = exact_match(self.columns(project_id), GENERAL)
        return match["id"] if match else None


def due_to_api(value):
    """Convert 'YYYY-MM-DD HH:MM' in Stockholm time to the UTC format the API expects."""
    local = datetime.strptime(value, "%Y-%m-%d %H:%M").replace(tzinfo=LOCAL_TZ)
    utc = local.astimezone(ZoneInfo("UTC"))
    return utc.strftime("%Y-%m-%dT%H:%M:%S+0000")


def build_body(task, project_id, column_id):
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
    if column_id:
        body["columnId"] = column_id
    return body


def resolve_task(task, default_project_id, resolver):
    """Return (projectId, columnId, note) for one task.

    - No list given: --project-id, or Inbox.
    - List doesn't exist: Inbox.
    - List exists, section given and matching (exactly or closely): that section.
    - List exists, section missing or unmatched: General.
    """
    if not task.get("list"):
        return default_project_id, None, ""
    if resolver is None:  # dry run without a token: show the names instead of IDs
        return f"<list '{task['list']}'>", f"<section '{task.get('section') or GENERAL}'>", ""

    project_id = resolver.project_id(task["list"])
    if project_id is None:
        return None, None, f"no list called '{task['list']}', so it went to Inbox"

    column_id = resolver.section_id(project_id, task["section"]) if task.get("section") else None
    if column_id is not None:
        return project_id, column_id, ""

    column_id = resolver.general_id(project_id)
    if column_id is None:
        return project_id, None, f"no General section in '{task['list']}', so it went to the list without a section"
    if task.get("section"):
        return project_id, column_id, f"no section matching '{task['section']}', so it went to General"
    return project_id, column_id, ""


def main():
    parser = argparse.ArgumentParser(description="Add tasks to TickTick.")
    parser.add_argument("tasks_file", nargs="?", default="-",
                        help="JSON file with a list of tasks, or '-' (the default) to read from standard input")
    parser.add_argument("--project-id", help="default list ID for tasks without a \"list\" field")
    parser.add_argument("--dry-run", action="store_true", help="print requests without creating tasks")
    args = parser.parse_args()

    if args.tasks_file == "-":
        tasks = json.load(sys.stdin)
    else:
        with open(args.tasks_file, encoding="utf-8") as f:
            tasks = json.load(f)

    token = load_token()
    if not args.dry_run and not token:
        sys.exit("No token found. Put it in API_KEY in the skill folder or set TICKTICK_TOKEN (or use --dry-run).")

    resolver = Resolver(token) if token else None
    failures = 0
    for task in tasks:
        title = task.get("title", "?")
        try:
            project_id, column_id, note = resolve_task(task, args.project_id, resolver)
            body = build_body(task, project_id, column_id)
        except (KeyError, ValueError) as err:
            print(f"SKIP {title!r}: {err}")
            failures += 1
            continue
        except urllib.error.HTTPError as err:
            print(f"FAIL {title!r}: HTTP {err.code} {err.read().decode('utf-8', 'replace')}")
            failures += 1
            continue
        except urllib.error.URLError as err:
            print(f"FAIL {title!r}: {err.reason}")
            failures += 1
            continue

        if args.dry_run:
            print(json.dumps(body, ensure_ascii=False, indent=2))
            continue

        try:
            created = api("POST", "/task", token, body)
            print(f"OK   {title!r} (id {created.get('id', '?')}){' - ' + note if note else ''}")
        except urllib.error.HTTPError as err:
            print(f"FAIL {title!r}: HTTP {err.code} {err.read().decode('utf-8', 'replace')}")
            failures += 1
        except urllib.error.URLError as err:
            print(f"FAIL {title!r}: {err.reason}")
            failures += 1

    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
