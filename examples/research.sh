#!/usr/bin/env bash
# Hayula Agents — example: research report, using plan mode (parallel sub-agents)
# Output: crypto-trends.md in the workspace (~/hayula-output).
set -euo pipefail
hayula --plan "Research the top 3 crypto trends this year. For each, find recent sources. \
Write a markdown report with citations to crypto-trends.md." "$@"
