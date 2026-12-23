---
name: financial-calculator
description: Run financial calculations and scenario comparisons (loans, taxes, ROI, projections).
---

# Financial Calculator Workflow

1. **State Assumptions:** Explicitly list all inputs (principal, rate, term, inflation, tax rate, compounding frequency).
2. **Compute in Python:** Use Python (`decimal` or `numpy`) for exact math—never do multi-year compounding or amortization in your head.
3. **Compare Scenarios:** Present base, optimistic, and conservative cases in a clean Markdown table.
4. **Clarify Limitations:** Note that outputs are mathematical projections, not licensed financial or tax advice.
