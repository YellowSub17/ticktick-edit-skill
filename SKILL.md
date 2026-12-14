---
name: ticktick-edit-skill
description: Add or write tasks for TickTick, either by running the bundled scripts (add tasks to a list and section, or read the user's lists, sections and tasks) or as one-line-per-task text for pasting. Use when the user wants tasks, to-dos or habits added to, found in or written for TickTick.
---

# Working with TickTick

Use this when the user wants tasks added to TickTick, wants to see their lists and sections, or wants tasks written out so they can paste them in.

## Preferred: add tasks with the script

Pasting is unreliable: dates and #tags in pasted text were not turned into due dates or tags. Use the bundled script when the user wants lists, sections, dates, priorities or tags to be set.

1. Write the task list as a JSON array. The script reads it from standard input, so the agent doesn't need to create a file. Only `title` is required:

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

- `list` is the name of the TickTick list. Matching ignores case, emoji and punctuation, so "work" finds "🩻Work".
- `section` is the section inside that list. Close spellings count, so "spidroin" finds "Spidrion".
- `due` is Europe/Stockholm local time, written as `YYYY-MM-DD HH:MM`. The script converts it to UTC.
- `priority` is one of `none`, `low`, `medium`, `high`.
- `tags` is a list of plain names without the #.
- `content` is an optional note.

2. Placement rules, which the script applies:
   - A task with a `list` that exists goes into that list.
   - If the list doesn't exist, the task goes to Inbox.
   - If the `section` matches an existing section (exactly or closely), the task goes there.
   - If `section` is missing or doesn't match any section, the task goes to "General".
   - A task without a `list` goes to `--project-id` if given, otherwise to Inbox.
   - The script prints a note whenever a task falls back, so the result is visible.

3. The sandbox can't reach TickTick, so don't try to run the script. Instead, give the user one command to paste into a terminal in the skill folder. Use a quoted heredoc so the JSON goes in unchanged. Show the dry run first, then the real run:

```
python3 scripts/ticktick_add_tasks.py --dry-run <<'EOF'
[ ...the JSON array... ]
EOF
```

```
python3 scripts/ticktick_add_tasks.py <<'EOF'
[ ...the same JSON array... ]
EOF
```

   Tell the user what to expect, such as which section each task should land in and any fallback notes.
4. The script needs an OAuth access token for the user's own account, read from `API_KEY` in the skill's root folder, or from `TICKTICK_TOKEN` if that is set. `API_KEY` is git-ignored and must never be committed, printed or pasted into chat. Never ask the user for their TickTick password.
5. If a run fails, the script prints the HTTP status and TickTick's error. Use that to fix the problem before changing the script.

## Reading lists, sections and tasks

To see what lists, sections and open tasks exist, or to find the right names before adding tasks, run:

```
python3 scripts/ticktick_read.py          # readable summary
python3 scripts/ticktick_read.py --json   # full structure
```

This script is read-only and never changes anything. Use it to check list and section names before writing a task file.

## Fallback: paste one task per line

Use this only when the user can't run the script.

- One task per line, as plain text. Put the details inline, for example "Renew passport Fri 18 Dec 9am".
- Do not paste subtasks, notes or multi-line blocks. Each line becomes a separate task, and indented or "- " lines stay as literal text.
- Tell the user that dates and #tags may need to be set by hand in TickTick, and that lists and sections need to be chosen by hand.

## Writing good titles

- Start with a verb. Keep titles to 3 to 8 words, with no trailing full stop. Example: "Renew passport".
- Split a task that has several steps into separate tasks, since subtasks can't be pasted.
- Check that each due date is in the future relative to today.
- Use 24-hour times unless the user asks otherwise.
