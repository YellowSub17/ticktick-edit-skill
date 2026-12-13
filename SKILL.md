---
name: ticktick-edit-skill
description: Write tasks for TickTick, either as a tasks file for the bundled script that adds them through TickTick's Open API, or as one-line-per-task text for pasting. Use when the user wants tasks, to-dos or habits added to or written for TickTick.
---

# Writing tasks for TickTick

Use this when the user wants tasks added to TickTick, or written out so they can paste them in.

## Preferred: add tasks with the script

Pasting is unreliable: dates and #tags in pasted text were not turned into due dates or tags. Use the bundled script when the user wants dates, priorities or tags to be set.

1. Write a JSON file (a list of objects). Only `title` is required:

```json
[
  {
    "title": "Renew passport",
    "due": "2026-12-18 09:00",
    "priority": "high",
    "tags": ["admin"],
    "content": "Check the expiry date on the old passport first."
  }
]
```

- `due` is Europe/Stockholm local time, written as `YYYY-MM-DD HH:MM`. The script converts it to UTC.
- `priority` is one of `none`, `low`, `medium`, `high`.
- `tags` is a list of plain names without the #.
- `content` is an optional note.

2. Tell the user to run:
   - `python3 scripts/ticktick_add_tasks.py tasks.json --dry-run` to preview
   - `python3 scripts/ticktick_add_tasks.py tasks.json` to add the tasks
   - Add `--project-id ID` to put them in one list. Without it, tasks go to Inbox.
3. The script needs an OAuth access token for the user's own account, read from `API_KEY` in the skill's root folder, or from `TICKTICK_TOKEN` if that is set. `API_KEY` is git-ignored and must never be committed, printed or pasted into chat. Never ask the user for their TickTick password.
4. The API details (endpoint, field names, token setup) are unverified. If a run fails, read the error the script prints and check TickTick's developer documentation before changing the script.

## Fallback: paste one task per line

Use this only when the user can't run the script.

- One task per line, as plain text. Put the details inline, for example "Renew passport Fri 18 Dec 9am".
- Do not paste subtasks, notes or multi-line blocks. Each line becomes a separate task, and indented or "- " lines stay as literal text.
- Tell the user that dates and #tags may need to be set by hand in TickTick.

## Writing good titles

- Start with a verb. Keep titles to 3 to 8 words, with no trailing full stop. Example: "Renew passport".
- Split a task that has several steps into separate tasks, since subtasks can't be pasted.
- Check that each due date is in the future relative to today.
- Use 24-hour times unless the user asks otherwise.
