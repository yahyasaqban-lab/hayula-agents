---
name: refactoring
description: Improve the structure of existing code without changing its behavior. Use when asked to clean up, simplify, split, rename, deduplicate or modernize code, or to prepare messy code for a new feature.
---
# Refactoring

**Contract:** behavior stays the same. If you find a bug, report it and fix it in a separate change.

## Before touching anything

1. Name the goal: which future change should become easier? With no answer, leave the code alone.
2. Run the tests and record the result. Start from a clean commit.
3. If coverage is thin, write characterization tests that capture what the code does **now**, including odd behavior.
4. Find every user of the code: callers, config, reflection, templates, serialized data, public API.

## Loop

One small step, run the tests, commit, repeat. If tests fail, revert the step instead of debugging forward. Keep moves and renames in separate commits from logic edits, so reviewers can follow them.

## Common moves

| Smell | Move |
|---|---|
| Long function | Extract steps with clear names |
| Deep nesting | Return early |
| Same change needed in many places | Extract the shared rule |
| Boolean argument that switches behavior | Two functions |
| Values always passed together | One type |
| Mixed I/O and logic | Pure core, thin outer layer |
| Dead code | Delete it; Git remembers |

Two similar blocks may be a coincidence. Merge them only if they must change together. Prefer some duplication to the wrong abstraction.

## Behavior that is easy to break

Error types and messages, ordering, log lines that monitoring reads, default values, laziness, floating-point order, timing, JSON field names, database column names.

## Large refactors

Do not rewrite everything at once. Put a boundary around the old part, build the new one behind it, move callers in groups, compare outputs, then delete the old one. The software stays releasable throughout.

## Stop when

The goal is met. Do not widen the scope to nearby code; list it as a suggestion.

## Report

What changed in structure, evidence that behavior is unchanged (tests before and after), any public names that moved, and bugs found but not fixed.
