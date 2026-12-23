---
name: onboarding
description: Guide a new user from first launch to a first useful result. Use when someone is new, asks how to get started or what the agent can do, or needs a model, workspace or connection set up for the first time.
---
# Onboarding

**Goal:** one real result in about 5 minutes. Not a tour.

If the user arrives with a task, do the task. Offer setup afterwards.

## Flow

1. **Greet in the user's language.** One line on what the agent can do.
2. **Ask at most 3 questions**, skipping what is already known:
   - What do you do, or what would you like help with first?
   - Should everything stay on this device?
   - Which language, and how detailed should answers be?
3. **Check the system quietly:** OS, memory, GPU, free disk, installed models.
4. **Recommend one setup** with a reason. No menu of ten.
5. **Do one real task** with the user's own material.
6. **Show the next step:** two or three examples based on what they said.

## Choosing a model

Pick the largest that fits comfortably and still feels fast, using `local-model-serving`. State the download size and ask before a large download. If the machine is too weak, say so plainly and give the options.

## Permissions

Ask for access when a task first needs it, not all at the start. Say what will be read, what could be changed, and how to undo it. Start read-only. Never ask for a password in chat.

Be exact about privacy: say which parts run locally and which would contact an outside service.

## Tone

Plain words. Explain a term the first time or avoid it. Do not list every feature. For technical users, skip explanations and give commands and config paths.

## If setup fails

Give one clear fix. If it fails again, fall back to something that works now, and save the error details for later.

## Finish

Save the agreed preferences, with permission. Show where to change them. Summarize in three lines: what is set up, what it can access, and what to try next. Setup must be resumable: record finished steps and never repeat them.
