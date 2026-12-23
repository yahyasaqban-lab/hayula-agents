---
name: performance-profiling
description: "Profile CPU, memory, I/O, and rendering bottlenecks before optimizing, and verify speedups with benchmarks."
---

# Performance Profiling Workflow

1. **Measure First:** Reproduce the slowdown with a deterministic benchmark script and record baseline p50/p95 latency, throughput, and peak memory before changing any code.
2. **Pick the Right Profiler:**
   - Python: `cProfile`, `py-spy`, or `tracemalloc`
   - Rust / native: `perf`, `cargo flamegraph`, or `cargo bench`
   - Databases: `EXPLAIN ANALYZE` to catch seq scans and N+1 queries
   - Web / UI: bundle analyzer, Lighthouse, and flamechart frame timings
3. **Fix the Hot Path:** Target the top 1–2 measured bottlenecks (algorithmic complexity, redundant I/O/serialization, batching, caching) rather than micro-optimizing cold code.
4. **Prove the Gain:** Re-run the exact same benchmark and report before/after numbers plus verify correctness tests still pass.
