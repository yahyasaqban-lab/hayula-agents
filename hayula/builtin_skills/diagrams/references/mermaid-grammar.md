# Mermaid Grammar & Anti-Footgun Reference

Load this reference before authoring non-trivial Mermaid diagrams or raw SVG so syntax stays valid across Mermaid v11 renderers and local models avoid common parse failures.

## Core Rules

1. **One grammar per fence:** the first non-empty line (after an optional `%%{init:...}%%`) MUST be the diagram declaration.
2. **One statement per line:** `A[Start] B[End]` is a syntax error — put each node or edge on its own line.
3. **Quote punctuation & Arabic/RTL labels:** use simple identifier IDs (`n1`, `api_gw`) and quote labels containing parentheses, brackets, colons, or Arabic (`api_gw["API Gateway (v2)"]`).
4. **Never invent declarations:**
   - Do NOT declare `barChart`, `lineChart`, or `areaChart` — use `xychart-beta`.
   - Do NOT declare `donut` — use `pie showData`.
   - Do NOT declare `gauge`, `heatmap`, `packetDiagram`, `tree`, `radar`, `venn`, `treemap`, or `wardley` (use `radar-beta`, `venn-beta`, `treemap-beta`, `treeView-beta`, `wardley-beta` only when explicitly requested).
5. **Prefer stable families:** `flowchart`, `sequenceDiagram`, `classDiagram`, `stateDiagram-v2`, `erDiagram`, `gantt`, `journey`, `mindmap`, `timeline`, `xychart-beta`, `pie`, `quadrantChart`.

## Vetted Templates & Pitfalls

### Flowchart / Sequence / State / ER
```mermaid
flowchart TD
  source["Source"] --> target["Target"]
```
```mermaid
sequenceDiagram
  participant User
  participant App
  User->>App: Send request
  App-->>User: Return response
```
```mermaid
stateDiagram-v2
  [*] --> Idle
  Idle --> Running : start
  Running --> [*] : stop
```

### Gantt (Dates & Durations Only)
```mermaid
gantt
  title Delivery Timeline
  dateFormat YYYY-MM-DD
  section Build
  Design :done, design_task, 2026-07-01, 5d
  Implementation :impl_task, after design_task, 10d
```
- Order is ALWAYS `:status, id, start-or-after, duration` (or `:id, start-or-after, duration` without status).
- **NEVER write `:after pred, id, duration`** — Mermaid parses `id` as a date and crashes.
- Valid status keywords are strictly `done`, `active`, `crit`, `milestone`.
- Never abuse Gantt durations to represent percentages, revenue, or rankings.

### Timeline
```mermaid
timeline
  title Release History
  2024 : Prototype
  2025 : Beta
  2026-07-15 : Launch
```
- Period token before `:` must contain **no colons** (use `02h47` instead of `02:47`). For sub-day timestamps, use `sequenceDiagram`.

### Quantitative Charts (`xychart-beta`, `pie`, `quadrantChart`)
```mermaid
xychart-beta
  title "Quarterly Revenue"
  x-axis "Quarter" [Q1, Q2, Q3, Q4]
  y-axis "USD millions" 0 --> 100
  bar [35, 52, 68, 81]
```
- Series syntax is strictly `bar [numbers]` or `line [numbers]` — never append a series name after `]`.
- `y-axis` must be a numeric range `min --> max`, never an array.
- Series length must match the `x-axis` category count.

```mermaid
pie showData
  title Model Usage Share
  "Local Qwen" : 62
  "Averroes" : 28
  "Other" : 10
```

```mermaid
quadrantChart
  title Priority Matrix
  x-axis Low Effort --> High Effort
  y-axis Low Impact --> High Impact
  quadrant-1 Strategic
  quadrant-2 Quick Wins
  quadrant-3 Fill-ins
  quadrant-4 Defer
  Feature A: [0.25, 0.85]
  Feature B: [0.75, 0.80]
```
- Coordinates must be in `[0, 1]`.

### Sankey (`sankey-beta`)
```mermaid
sankey-beta
Funding,Infrastructure,18
Funding,Applications,15
```
- Strictly CSV rows `Source,Target,Number` right under `sankey-beta`. No `title`, brackets, arrows, or colon edges inside the fence.

## Raw Offline SVG
- Start with `<svg viewBox="0 0 W H" xmlns="http://www.w3.org/2000/svg">` and close with `</svg>`.
- Keep styles, `<defs>`, and text inline; never embed `<script>`, external fonts, or remote `href` URLs.
