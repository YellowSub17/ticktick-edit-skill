---
name: ticktick-edit-skill
description: Add tasks to the user's TickTick lists and sections, or read their lists, sections and open tasks, by giving them a terminal command to run. Use when the user wants a task added to TickTick, wants to see their TickTick lists, or wants tasks written for TickTick.
---

# Working with TickTick

The user runs one script, `ticktick_edit.py`, from their terminal. It's a symlink in `~/.local/bin`, so the command works from any folder. The sandbox can't reach TickTick, so never try to run the script yourself. Give the user a command to paste.

## Adding tasks

1. Write a JSON array of tasks. Only `title` is required:

```json
[
  {
    "title": "Write paper",
    "list": "Work",
    "section": "Spidrion",
    "due": "2026-12-18 09:00",
    "priority": "high",
    "tags": ["admin"],
    "content": "Optional note."
  }
]
```

- `list` is the TickTick list name. Matching ignores case, emoji and punctuation, so "work" finds "🩻Work".
- `section` is the section inside that list. Close spellings count, so "spidroin" finds "Spidrion".
- `due` is Europe/Stockholm local time, written as `YYYY-MM-DD HH:MM`.
- `priority` is `none`, `low`, `medium` or `high`.
- `tags` is a list of plain names without the #.
- `content` is an optional note.

2. Placement rules, which the script applies:
   - A task with a `list` that exists goes into that list.
   - If the list doesn't exist, the task goes to Inbox.
   - If `section` matches a section in that list, exactly or closely, the task goes there.
   - If `section` is missing or doesn't match, the task goes to "General".
   - A task without a `list` goes to Inbox.
   - The script prints a note whenever a task falls back, so the user can see where it went.

3. Give the user the command as one code block, dry run first, then the real run. Use a quoted heredoc so the JSON is pasted unchanged:

```
ticktick_edit.py --dry-run <<'EOF'
[ ...the JSON array... ]
EOF
```

```
ticktick_edit.py <<'EOF'
[ ...the same JSON array... ]
EOF
```

4. Tell the user what to expect for each task: which list and section it should land in, and any fallback the script will note.

## Reading lists, sections and tasks

To check what lists, sections and open tasks exist, or to find the right names before adding tasks, give the user:

```
ticktick_edit.py --lists
```

This is read-only. Add `--json` for the full structure.

## Notes

- The script needs an access token. It reads `API_KEY` from the repo folder, or `TICKTICK_TOKEN` if that's set. Never ask the user for their TickTick password, and never ask them to paste the token into chat.
- If the script prints `FAIL` with an HTTP status, tell the user the message exactly as printed, and don't guess at a fix.
