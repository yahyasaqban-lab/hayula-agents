---
name: skill-creator
description: Create or improve a skill (reusable instructions saved for future runs). Use when the user asks to make a skill, to save how to do a task, or to "remember how to do this" as a procedure.
---

# Creating a skill

A skill is a folder with a `SKILL.md` file: YAML front matter with `name` and `description`, then Markdown instructions. Optional extra files (scripts, templates, reference notes) go in the same folder. Save skills with the `save_skill` tool; the user is asked to approve.

## 1. Understand the job

Before writing, be sure you know:
- what the skill should do, with one or two concrete example requests;
- what a good result looks like (format, length, language, where files go);
- anything the user always wants (tone, sources to prefer or avoid, steps they never want skipped).

If you just did the task with the user, use what worked in this conversation. Otherwise ask, briefly, for what you can't infer.

## 2. Write the description

The description is the only part the agent sees before loading the skill, so it decides when the skill is used.
- Say what it does **and when to use it**, in one line: `Write the weekly sales report from sales.xlsx. Use when asked for the weekly report or a sales summary.`
- Include the words a user would actually say (Arabic and English if the user writes both).
- Keep it under about 250 characters.

## 3. Write the instructions

- Write steps the agent can follow, in order, as direct instructions ("Read…", "Check…", "Write…").
- Name the tools to use (`web_search`, `browse`, `read_file`, `edit_file`, `run_python`, `run_command`, `spawn_agents`, `write_file`, `create_document`).
- Give the exact output format: headings, file names, language.
- Explain *why* for anything non-obvious, so the agent can handle cases you didn't list.
- Put long reference material (style guides, field lists) in a separate file such as `reference.md` and say when to read it, so the main file stays short.
- Put code that should run the same way every time in a script (e.g. `scripts/make_report.py`) passed in `files`, and tell the agent to run it with its full path under the skill folder.
- Don't include secrets, API keys or personal data.

## 4. Name and save

- Name: lowercase letters, digits and dashes, e.g. `weekly-sales-report`.
- Call `save_skill` with `name`, `description`, `instructions` and, if needed, `files` (relative path → text).
- To change an existing skill, load it with `use_skill`, edit the text, and save it again under the same name.

## 5. Check it

After saving, tell the user the skill's name, what will trigger it, and where it was saved. If practical, try it once on a small example and fix what didn't work.
