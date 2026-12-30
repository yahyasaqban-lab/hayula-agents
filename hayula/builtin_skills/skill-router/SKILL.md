---
name: skill-router
description: Choose which skill to load when many are installed, and keep the collection easy to route. Use when several skills could match a request, when the wrong skill keeps loading, or when adding, merging or auditing skills.
---
# Skill router

## Routing a request

1. **Name the output and the action.** "Fix the totals in report.xlsx" means: edit, spreadsheet file.
2. **An explicit skill name from the user wins.**
3. **Shortlist up to 3** by description, not by name.
4. **Pick the most specific.** Then prefer the one matching the *output*, not the input. A PDF turned into slides needs the slides skill to build, and the PDF reader only to extract.
5. **Load one.** Add a second only for a separate stage.
6. **If none fits, use none.** A wrong skill is worse than no skill.

Do not ask the user to choose a skill. Ask only if the *desired result* is unclear.

## Tie-breakers for commonly confused skills

| Request | Use | Not |
|---|---|---|
| Read or extract from a PDF | `pdf-reading` | `pdf` |
| Create, merge, fill or split a PDF | `pdf` | `pdf-reading` |
| Uploaded file of unknown type | `file-reading` | a format skill |
| Word file named | `docx` | `docs` |
| Document, no format named | `docs` | `docx` |
| Write a document together in stages | `doc-coauthoring` | `docs` |
| Find new information | `deep-research` | `synthesize-research` |
| Make sense of material already held | `synthesize-research` | `deep-research` |
| Extract data from many pages | `web-scraping` | `browser-automation` |
| Click, log in, submit on a site | `browser-automation` | `computer-use` |
| Native desktop app | `computer-use` | `browser-automation` |
| Test your own web app | `webapp-testing` | `browser-automation` |
| Known bug, unknown cause | `debugging` | `code-review` |
| Judge a change before merging | `code-review` | `security-audit` |
| Whole-system security check | `security-audit` | `code-review` |
| Production is down now | `incident-response` | `debugging` |
| Numbers to a chart | `dataviz` | `data-analysis` |
| Boxes and arrows | `diagrams` | `dataviz` |
| Motion graphics / promo video from scratch in code | `video-making` | `video-montage` |
| 3D animated film or cartoon in code (no Blender) | `video-3d-director` | `video-making` |
| Edit/cut existing raw footage, remove silence, burn captions | `video-montage` | `video-making` |
| HeyGen HyperFrames CLI, sub-compositions, batch HTML-to-MP4 | `hyperframes-studio` | `video-montage` |

Edit this table to match the skills actually installed.

## Index and lint

```bash
python scripts/build_index.py path/to/skills --out INDEX.md
```
Writes a compact index and warns about missing or invalid front matter, name and folder mismatches, long descriptions and pairs of similar descriptions. Similarity is word overlap only, so treat its pairs as places to look.

## Scaling

With many skills, do not put every description in the prompt. Use two steps: choose a group (documents, engineering, models, security, product, personal), then a skill inside it. Or retrieve the top 5 by embedding and let the model choose or decline.

## Measuring

Keep a test file of real requests: at least 3 that should trigger each skill and 2 near misses that should not, in every language users write, including Arabic. Track correct picks, wrong picks and needless loads. Rerun after any description change.

**Fixing a wrong pick:** edit the description first. Say what it does, when to use it, and when not to. If two skills still collide, merge them.
