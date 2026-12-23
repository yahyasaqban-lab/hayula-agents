---
name: architecture-adr
description: "Design software systems, evaluate architectural trade-offs, and write Architecture Decision Records (ADRs)."
---

# Architecture & ADR Workflow

1. **Clarify Constraints:** Confirm functional requirements, scale targets, latency/memory budgets, security boundaries, and offline/local-first constraints before choosing components.
2. **Model Clearly:** Draw focused Mermaid component/sequence diagrams (C4-style boundaries, data flow, failure paths) keeping diagrams compact and readable.
3. **Compare Options:** Present 2–3 concrete options in a trade-off matrix covering complexity, performance, maintainability, cost, and migration risk.
4. **Write the ADR:** Save `docs/adr/NNNN-title.md` with sections: `Status` (`Proposed`/`Accepted`/`Superseded`), `Context`, `Decision`, `Consequences` (positive and negative), and `Alternatives Considered`.
