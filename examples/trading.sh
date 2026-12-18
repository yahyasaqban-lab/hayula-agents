#!/usr/bin/env bash
# Hayula Agents — example: market analysis (Arabic reply)
# The agent fetches BTC/USD data, computes RSI, MACD and volume with Python,
# and writes the analysis to trading-analysis.md in the workspace (~/hayula-output).
# Not financial advice.
set -euo pipefail
hayula --lang ar "Fetch the last 90 days of BTC/USD daily prices from a public API, \
calculate RSI(14), MACD(12,26,9) and volume trends with Python, and write a short analysis \
to trading-analysis.md." "$@"
