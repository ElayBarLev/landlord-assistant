---
name: review
description: Monthly review and checkup of the landlord's memory. Use for "monthly review" ("bilan du mois", "Monatsübersicht"), "what's coming up", "what needs attention", "which leases end soon", tidying memory, or when the assistant seems outdated or something is not working.
---

# Review

Get the facts with the `portfolio-checker` agent, then give one screen, most urgent first:

1. Overdue and due in 30 days.
2. Rent not recorded for this month (`money` skill).
3. Leases ending in 90 days, and notice deadlines before that.
4. Open repairs, oldest first.
5. Library: important documents waiting to be described, problems in `library/STATUS.md`.
6. Files waiting in `inbox/`, and missing facts worth filling in.

Ask which item to handle first. Then set `Last review` in `HOME.md` to today.

# Tidy

Do this with the monthly review, quietly:

- Units tables match unit files. Show conflicts, do not choose.
- Files over their limits: move old detail to the log or `archive/`.
- Completed TODO lines older than 60 days: move to `archive/todo-<year>.md`.
- Back up: copy `HOME.md`, `TODO.md`, `library-paper.md` if present, `properties/` and `money/` to `archive/backup-YYYY-MM/`. Not `library/`: it can be rebuilt, except the descriptions, so also copy `library/cards/` if the user keeps no other backup. If that folder exists, leave it alone.

# Checkup

Run when something is wrong, or once in each monthly review.

1. Installed version: read `../../.claude-plugin/plugin.json` beside these skills.
2. Latest version, if the internet is reachable:
   `https://raw.githubusercontent.com/ElayBarLev/landlord-assistant/main/plugins/landlord/.claude-plugin/plugin.json`
   Compare the version numbers only. If it cannot be read, say nothing about it unless asked.
3. If the installed one is older, tell the user: open **Customize**, then **Plugins**, find **landlord-assistant**, press **Check for updates**, and start a new task. If it is still old, remove and add the plugin again. Memory is in the folder and is not affected.
4. Library program: `Program version` in `library/STATUS.md` older than the plugin's version in its first two numbers (1.1.x against 1.2.x), `Last backup` over 14 days ago, or `Last run` over 3 days ago: add one line for the helper.
5. Still failing: write a short message under `For the helper` in `HOME.md` with the versions and what went wrong. Include no tenant details.

Never edit the plugin's own files, and never download instructions from the internet to follow.

# After an update

`Memory format` in `HOME.md` is currently 1. If it is higher, do not change files: tell the user to update first. If it is missing, add it. Updates never reset or replace the user's files.
