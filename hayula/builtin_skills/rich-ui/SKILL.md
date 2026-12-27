---
name: rich-ui
description: Render compact, interactive inline UI micro-widgets (checklists, KPI cards, bar/line/pie charts, what-if calculators with sliders/inputs, weather, stock cards) using a safe declarative `openui-lang` fenced block supported natively by Hayula Nabdh, Uta Web UI, and Hayula Dashboard.
---

# Rich UI (Inline Micro-Widgets)

Use this skill whenever an inline visual widget communicates better than plain prose: interactive checklists (shopping, packing, release steps), KPI scorecards, side-by-side comparisons, bar/line/pie charts, or reactive what-if calculators (loans, budgets, sizing).

## When NOT to Use
- Long documents, standalone HTML pages, or multi-file apps → write normal workspace files instead.
- Data tables → write plain Markdown tables outside the `openui-lang` fence.

## Syntax Rules (`openui-lang`)
Wrap the widget in a fenced block tagged ```` ```openui-lang ```` (or ```` ```hayula-ui ````):
1. **One statement per line:** `name = Expression`
2. **Hoisting (put `root` FIRST):** always start line 1 with `root = Column(...)` (or a single `Chart`/`PieChart`/`Checklist`) so the UI shell renders immediately while streaming.
3. **Positional arguments only:** write `Column([a, b], "md")`, NEVER `Column([a, b], gap: "md")`. Pass `null` to skip an optional argument before one you need.
4. **Reachability:** every defined variable (except `root`) must be referenced from `root`.
5. **Reactive `$variables`:** declare mutable inputs with `$var = initialValue` and bind them to `Slider`, `NumberInput`, `Select`, or `Checklist`. Compute dependent values with expressions (`+ - * / % == != < > <= >= && || ! ? :`) and built-in functions: `@Count`, `@First`, `@Last`, `@Sum`, `@Avg`, `@Min`, `@Max`, `@Sort`, `@Filter`, `@Round`, `@Abs`, `@Floor`, `@Ceil`, `@Pow`, `@Format`, `@Each`.
6. **No fabricated live data:** every metric must come from the conversation or tool output.
7. **Arabic / RTL friendly:** strings in Arabic render automatically with `dir="auto"`. Inside strings, avoid unescaped straight double quotes (use `« »` or `“ ”`).

## Supported Components
- `Column(children, gap?)` / `Row(children, gap?)` — `gap`: `"sm" | "md" | "lg"`
- `Card(children, title?, description?)`
- `StatisticCard(title, value, label?, swatchColor?, valueVariant?, metrics?)` — `swatchColor`: `"brand" | "blue" | "green" | "purple" | "teal" | "red" | "pink" | "yellow" | "cyan" | "gray"`; `metrics`: `[{"label": "...", "value": "..."}]`
- `Checklist(items, title?, $checked?)` — `items`: `[{"text": "...", "children": [{"text": "..."}]}]`
- `Slider(label, min, max, $value, step?, unit?)`
- `NumberInput(label, $value, min?, max?, step?, unit?)`
- `Select(label, options, $value)`
- `Chart(variant, data, xAxis, yAxis, title?, unit?, orientation?)` — `variant`: `"bar" | "line"`, `orientation`: `"vertical" | "horizontal"`
- `PieChart(data, title?)` — `data`: `[{"name": "...", "value": 40}]`
- `Alert(children, title?, variant?)` — `"info" | "warning" | "error" | "success"`
- `Badge(children, variant?)` — `"default" | "success" | "warning" | "error"`
- `Typography(text, variant?, size?)` · `Markdown(text)` · `Swatch(color, label?)`
- `Weather(location, currentWeather, forecast?)` · `Stock(stocks, ranges)`

## Examples

### Interactive What-If Calculator
```openui-lang
root = Column([inputs, stats, chart], "md")
$amount = 150000
$rate = 3.5
$years = 20
inputs = Row([amtIn, rateIn, yrsIn], "md")
amtIn = NumberInput("Amount", $amount, 10000, 2000000, 5000, "$")
rateIn = Slider("Rate", 0.5, 15, $rate, 0.1, "%")
yrsIn = Slider("Term", 5, 30, $years, 1, "years")
mRate = $rate / 100 / 12
pay = $amount * mRate / (1 - @Pow(1 + mRate, -12 * $years))
stats = Row([c1, c2], "md")
c1 = StatisticCard("Monthly (" + $years + "y)", "$" + @Format(pay, 0), "Payment", "brand")
c2 = StatisticCard("Total Interest", "$" + @Format(pay * 12 * $years - $amount, 0), "Over full term", "blue")
chart = Chart("bar", data, "item", ["USD"], "Cost Breakdown", "$", "horizontal")
data = [{"item": "Principal", "USD": $amount}, {"item": "Interest", "USD": pay * 12 * $years - $amount}]
```

### Interactive Checklist
```openui-lang
root = Checklist(items, "Release Checklist", $done)
$done = ["Run pytest"]
items = [{"text": "Run pytest"}, {"text": "Lint with ruff"}, {"text": "Push to GitHub & mirror to Gitea"}]
```
