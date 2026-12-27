---
name: diagrams
description: Make diagrams (flowcharts, sequence, architecture, timelines, mind maps) and charts (bar, line, pie) as files. Use when the user asks to draw, visualise, chart or plot something.
---

# Diagrams and charts

Pick the simplest way that works on the user's machine, and always save the result as a file in the workspace and give the path.

## Diagrams: Mermaid

Write Mermaid, which needs nothing installed:

- **Markdown file** (`diagram.md`) with a fenced ```` ```mermaid ```` block. It renders on GitHub, GitLab, Obsidian and many editors.
- **HTML file** (`diagram.html`) the user can double-click to open in a browser:

```html
<!doctype html><html><head><meta charset="utf-8"></head>
<body><pre class="mermaid">
flowchart TD
  A[Start] --> B{Decision}
  B -->|Yes| C[Do it]
  B -->|No| D[Stop]
</pre>
<script type="module">
import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";
mermaid.initialize({ startOnLoad: true });
</script></body></html>
```

The HTML version needs internet the first time it opens. For a PNG or SVG without a browser, use the Mermaid CLI if Node is installed: `npx -y @mermaid-js/mermaid-cli -i diagram.mmd -o diagram.svg` (the first run downloads a browser and can take minutes).

Mermaid tips: read `references/mermaid-grammar.md` before writing Gantt, timeline, `xychart-beta`, `quadrantChart`, or `sankey-beta` diagrams to avoid common syntax errors. Quote labels with special characters (`A["Price (SAR)"]`), use `flowchart LR` for wide diagrams, and keep to ~15 nodes.

## Offline-First Rule
When running offline or air-gapped, prefer fenced Mermaid `.md`, inline self-contained `<svg viewBox="...">` (no external fonts/CDNs), inline `openui-lang` charts (see `rich-ui`), or local Python `matplotlib` over CDN-loaded HTML scripts.

## Charts

1. **Python + matplotlib** for PNG files. Check first with `run_python`: `import matplotlib`. If it's missing, installing it (`pip install matplotlib`) needs the user's approval; if they'd rather not, use option 2.
   - Call `matplotlib.use("Agg")` before importing pyplot, save with `plt.savefig("chart.png", dpi=150, bbox_inches="tight")`, and don't call `plt.show()`.
   - **Arabic text**: matplotlib draws Arabic letters unjoined and left-to-right. Reshape every Arabic label first: `pip install arabic-reshaper python-bidi`, then `from bidi.algorithm import get_display; import arabic_reshaper; label = get_display(arabic_reshaper.reshape(text))`. Use a font with Arabic glyphs (e.g. "Arial", "Noto Naskh Arabic", "Tahoma").
2. **HTML + Chart.js** when Python libraries aren't available or the user wants something interactive: one `chart.html` that loads `https://cdn.jsdelivr.net/npm/chart.js` and draws on a `<canvas>`. Browsers handle Arabic correctly; set `<html dir="rtl" lang="ar">` for Arabic pages.

## Good charts

- Title, axis labels with units, and a legend only when there is more than one series.
- Bar charts start at zero. Use a line chart for time, bars for comparing categories, and pie charts only for a few parts of a whole.
- Put the data source under the chart when the data came from somewhere.
