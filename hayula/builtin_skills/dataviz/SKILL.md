---
name: dataviz
description: Design clear, accurate and accessible charts and dashboards in any tool. Use before creating or restyling a chart, choosing chart types or colors, or fixing a misleading or cluttered visual. Not for flowcharts or architecture diagrams.
---
# Data visualization

## Before drawing

Write the one sentence the chart should prove. It becomes the title: "Support tickets halved after March", not "Tickets by month". If one number says it, show the number. If exact values matter, use a table.

## Pick the form

| Question | Chart |
|---|---|
| Change over time | Line |
| Compare categories | Horizontal bar, sorted |
| Parts of a whole | Stacked bar; pie only for 2-3 parts |
| Relationship | Scatter |
| Distribution | Histogram or box plot |
| Two dimensions of intensity | Heatmap |
| Status against a goal | Number with target |

Avoid 3D and dual axes. Use two charts, or index both series to 100. For more than about 5 lines, use small multiples or gray out all but one.

## Honesty

- Bars start at zero. Lines need not, but label the axis.
- Show gaps in the data as gaps.
- State units, period, sample size and source.
- Show uncertainty when it affects the conclusion.
- Mark incomplete periods, such as the current month.
- Do not imply cause from correlation.

## Color

- Categories: distinct hues, at most about 7, the same meaning in every chart.
- Low to high: one hue, light to dark. Around a midpoint: two hues with a neutral middle.
- Never color alone: add labels, shapes or line styles.
- Contrast at least 3:1 for marks and 4.5:1 for text. Check a color-blind simulation, and dark mode if used.
- Start gray. Add color only to what matters.

## Clean up

Label lines directly instead of using a legend. Use light gridlines or none, no borders, readable text, and rounded numbers with separators. Annotate the event that explains the change.

## Arabic charts

Set the title, labels and legend right to left, with a font that shapes Arabic. Time axes commonly stay left to right; follow the publication's convention and be consistent. Use one digit style. See `arabic-nlp-rtl`.

## Dashboards

The most important number goes at the top, on the reading-start side. Each number shows a comparison: target or prior period. Limit to what someone will act on. Show the last refresh time, and design the empty, loading and error states.

## Verify

Render it and **look at it** at final size, including on a phone. Check for overlaps and clipped labels. Recompute two or three points from the source data. Ask: does a stranger get the message in 5 seconds?
