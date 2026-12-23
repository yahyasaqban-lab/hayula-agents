---
name: data-analysis
description: Analyze datasets with pandas/duckdb and generate reproducible summary tables and charts.
---

# Data Analysis Workflow

1. **Profile First:** Check row counts, column types, missing values, and duplicates before aggregating.
2. **Compute in Code:** Use `pandas` or `duckdb` for all aggregations—never estimate numbers by eye.
3. **Visualize:** Export clean, labeled charts (`matplotlib`/`plotly`) and summarize key findings with exact figures.
