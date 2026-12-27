---
name: create-skill-from-knowledge
description: Distill a genuinely repeatable workflow already supported by persistent memory or Siyaq bullets into a reusable SKILL.md after user confirmation. Do not turn isolated facts, trivia, or one-off notes into Skills.
---

# Create a Skill from Knowledge

Identify a genuinely repeatable workflow grounded in the user's stored memory (`memory.db`, `hayula-siyaq` bullets, or workspace notes) and promote it into a clean, reusable `SKILL.md` after confirmation.

## 1. Qualify Candidates Strictly

A candidate is viable **only** when stored context provides real evidence for most of:
- A recurring trigger or situation (e.g., weekly repo audit, bilingual release notes, meeting prep, incident postmortem).
- A concrete, repeatable deliverable and recognizable quality bar.
- Stable steps, decision rules, constraints, or templates.
- Meaningful time saved or consistency gained on future runs.

**Reject:** biography, isolated facts, one-off events, temporary status, secrets/sensitive data (suggest `sanitize-knowledge` instead without repeating values), or workflows already covered by an existing skill (offer to refine the existing skill instead of duplicating it).

## 2. Propose Up to 3 Ranked Candidates

If no candidate clears the bar, say so plainly — never fabricate a generic skill. Otherwise present at most 3 candidates ranked by repeat value, specifying for each:
1. Short kebab-case skill name.
2. When it triggers.
3. What it produces.
4. Which saved memory patterns make it tailored.
5. Any missing detail or freshness risk.

Wait for the user to choose and confirm the candidate before writing any files.

## 3. Author Clean Separation

- Follow `skill-creator` conventions (`name` + routing `description` in YAML frontmatter).
- **Keep volatile personal facts in memory**, not hardcoded in the skill. Write stable workflow instructions that consult memory at runtime so future memory updates stay effective automatically.
- Match the user's conversation language.
