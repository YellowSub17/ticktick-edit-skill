#!/usr/bin/env python3
"""Add tasks to TickTick, or list your lists, sections and open tasks.

Setup:
  1. Register an app at the TickTick developer site and complete OAuth to get an
     access token for your own account.
  2. Save the token in a file named API_KEY next to this script. Keep API_KEY out of
     Git. Alternatively, export TICKTICK_TOKEN="...", which takes priority.

Add tasks (reads a JSON array from standard input, or from a file):
  python3 ticktick_edit.py <<'EOF'
  [{"title": "Sugar", "list": "Shopping", "section": "General"}]
  EOF
  python3 ticktick_edit.py --dry-run < tasks.json     # preview without creating anything
  python3 ticktick_edit.py --project-id ID < tasks.json  # default list for tasks without "list"

List your lists, sections and open tasks (read-only):
  python3 ticktick_edit.py --lists
  python3 ticktick_edit.py --lists --json

Each task needs only "title". Optional fields:
  "list", "section", "due" (Europe/Stockholm, "YYYY-MM-DD HH:MM"),
  "priority" (none | low | medium | high), "tags" (list of names), "content" (note).

Placement rules:
  - A task with "list" goes to that list if it exists (close names count, e.g. "work"
    for "🩻Work"). If the list doesn't exist, the task goes to Inbox.
  - Inside the list, "section" goes to the matching section (close spellings count,
    e.g. "spidroin" for "Spidrion"). If "section" is missing or doesn't match, the task
    goes to "General".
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
GENERAL = "General"

# realpath follows symlinks, so API_KEY is found next to the real script even when run via a link
SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
KEY_FILE = os.path.join(SCRIPT_DIR, "API_KEY")


def load_token():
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
    """Lowercase and keep only letters and digits, so case, emoji and punctuation don't matter."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


def find_by_name(items, name, kind):
    """Exact match first, then a unique partial match. Raises ValueError otherwise."""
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
    raise ValueError(f"'{name}' matches several {kind}s. Available: {names}")


class Resolver:
    """Looks up list and section IDs once per run."""

    def __init__(self, token):
        self.token = token
        self._projects = None
        self._columns = {}

    def project_id(self, list_name):
        """List ID, or None if no list matches (or several do)."""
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
        """Section ID for an exact or close match, otherwise None."""
        columns = self.columns(project_id)
        exact = [c for c in columns if normalise(c.get("name", "")) == normalise(section_name)]
        if len(exact) == 1:
            return exact[0]["id"]
        by_name = {normalise(c.get("name", "")): c["id"] for c in columns}
        close = difflib.get_close_matches(normalise(section_name), list(by_name), n=1, cutoff=0.75)
        return by_name[close[0]] if close else None

    def general_id(self, project_id):
        exact = [c for c in self.columns(project_id) if normalise(c.get("name", "")) == normalise(GENERAL)]
        return exact[0]["id"] if len(exact) == 1 else None


def due_to_api(value):
    """'YYYY-MM-DD HH:MM' in Stockholm time, to the UTC format the API expects."""
    local = datetime.strptime(value, "%Y-%m-%d %H:%M").replace(tzinfo=LOCAL_TZ)
    return local.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%S+0000")


def build_body(task, project_id, column_id):
    body = {"title": task["title"], "priority": PRIORITY[task.get("priority", "none")]}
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
    """Return (projectId, columnId, note) for one task. See the placement rules above."""
    if not task.get("list"):
        return default_project_id, None, ""
    if resolver is None:  # dry run without a token: show names instead of IDs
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


def add_tasks(args, token):
    tasks = json.load(sys.stdin)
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
            if note:
                print(f"# {note}")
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
    return 1 if failures else 0


def fetch_structure(token):
    """Every list with its sections and open tasks."""
    result = []
    for project in api("GET", "/project", token):
        pid = project["id"]
        data = api("GET", f"/project/{pid}/data", token)
        columns = data.get("columns") or []
        names = {c["id"]: c.get("name", "") for c in columns}
        result.append({
            "id": pid,
            "name": project.get("name", ""),
            "viewMode": project.get("viewMode", ""),
            "sections": [{"id": c["id"], "name": c.get("name", "")} for c in columns],
            "tasks": [
                {
                    "id": t.get("id"),
                    "title": t.get("title", ""),
                    "dueDate": t.get("dueDate"),
                    "priority": t.get("priority"),
                    "tags": t.get("tags", []),
                    "section": names.get(t.get("columnId")),
                    "sectionId": t.get("columnId"),
                }
                for t in (data.get("tasks") or [])
                if t.get("status", 0) == 0  # 0 = open, 2 = completed
            ],
        })
    return result


def print_structure(lists):
    for lst in lists:
        print(f"LIST: {lst['name']}  (id {lst['id']}, view {lst['viewMode'] or 'list'})")
        for s in lst["sections"]:
            print(f"  SECTION: {s['name']}  (id {s['id']})")
        if not lst["sections"]:
            print("  (no sections)")
        for t in lst["tasks"]:
            section = f" [{t['section']}]" if t["section"] else ""
            due = f" due {t['dueDate']}" if t["dueDate"] else ""
            print(f"  - {t['title']}{section}{due}")
        print()


def main():
    parser = argparse.ArgumentParser(description="Add tasks to TickTick, or list lists, sections and tasks.")
    parser.add_argument("--lists", action="store_true", help="list your lists, sections and open tasks (read-only)")
    parser.add_argument("--json", action="store_true", help="with --lists, print the full structure as JSON")
    parser.add_argument("--project-id", help="default list ID for tasks without a \"list\" field")
    parser.add_argument("--dry-run", action="store_true", help="show what would be sent, without creating tasks")
    args = parser.parse_args()

    token = load_token()
    if not token and not (args.dry_run and not args.lists):
        sys.exit(f"No token found. Put it in API_KEY next to this script ({KEY_FILE}) or set TICKTICK_TOKEN.")

    try:
        if args.lists:
            lists = fetch_structure(token)
            if args.json:
                print(json.dumps(lists, ensure_ascii=False, indent=2))
            else:
                print_structure(lists)
            return 0
        return add_tasks(args, token)
    except urllib.error.HTTPError as err:
        sys.exit(f"HTTP {err.code}: {err.read().decode('utf-8', 'replace')}")
    except urllib.error.URLError as err:
        sys.exit(f"Network error: {err.reason}")


if __name__ == "__main__":
    sys.exit(main())
