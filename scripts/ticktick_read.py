#!/usr/bin/env python3
"""List TickTick lists (projects), their sections (columns) and open tasks.

Read-only: this script only sends GET requests and never changes anything.

Usage:
  python3 ticktick_read.py                # readable summary
  python3 ticktick_read.py --json         # full structure as JSON, for an agent to read
  python3 ticktick_read.py --json > lists.json

The token is read the same way as ticktick_add_tasks.py: from TICKTICK_TOKEN if
set, otherwise from the API_KEY file in the skill's root folder. Keep API_KEY
out of Git and never print it.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

API_BASE = "https://api.ticktick.com/open/v1"
SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY_FILE = os.path.join(SKILL_ROOT, "API_KEY")


def load_token():
    token = os.environ.get("TICKTICK_TOKEN", "").strip()
    if token:
        return token
    if os.path.isfile(KEY_FILE):
        with open(KEY_FILE, encoding="utf-8") as f:
            return f.read().strip()
    return ""


def get(path, token):
    req = urllib.request.Request(
        API_BASE + path,
        headers={"Authorization": f"Bearer {token}"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_structure(token):
    """Return every list with its sections and open tasks."""
    projects = get("/project", token)
    result = []
    for project in projects:
        pid = project["id"]
        data = get(f"/project/{pid}/data", token)
        columns = data.get("columns") or []
        tasks = data.get("tasks") or []
        column_names = {c["id"]: c.get("name", "") for c in columns}
        result.append({
            "id": pid,
            "name": project.get("name", ""),
            "kind": project.get("kind", ""),
            "viewMode": project.get("viewMode", ""),
            "sections": [{"id": c["id"], "name": c.get("name", "")} for c in columns],
            "tasks": [
                {
                    "id": t.get("id"),
                    "title": t.get("title", ""),
                    "status": t.get("status"),
                    "dueDate": t.get("dueDate"),
                    "priority": t.get("priority"),
                    "tags": t.get("tags", []),
                    "section": column_names.get(t.get("columnId"), None),
                    "sectionId": t.get("columnId"),
                }
                for t in tasks
                if t.get("status", 0) == 0  # 0 = open, 2 = completed
            ],
        })
    return result


def print_summary(lists):
    for lst in lists:
        print(f"LIST: {lst['name']}  (id {lst['id']}, view {lst['viewMode'] or 'list'})")
        if lst["sections"]:
            for s in lst["sections"]:
                print(f"  SECTION: {s['name']}  (id {s['id']})")
        else:
            print("  (no sections)")
        for t in lst["tasks"]:
            section = f" [{t['section']}]" if t["section"] else ""
            due = f" due {t['dueDate']}" if t["dueDate"] else ""
            print(f"  - {t['title']}{section}{due}")
        print()


def main():
    parser = argparse.ArgumentParser(description="Read TickTick lists, sections and open tasks.")
    parser.add_argument("--json", action="store_true", help="print the full structure as JSON")
    args = parser.parse_args()

    token = load_token()
    if not token:
        sys.exit("No token found. Put it in API_KEY in the skill folder or set TICKTICK_TOKEN.")

    try:
        lists = fetch_structure(token)
    except urllib.error.HTTPError as err:
        sys.exit(f"HTTP {err.code}: {err.read().decode('utf-8', 'replace')}")
    except urllib.error.URLError as err:
        sys.exit(f"Network error: {err.reason}")

    if args.json:
        print(json.dumps(lists, ensure_ascii=False, indent=2))
    else:
        print_summary(lists)


if __name__ == "__main__":
    main()
