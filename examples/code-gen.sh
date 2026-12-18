#!/usr/bin/env bash
# Hayula Agents — example: code generation
# The agent researches the CoinGecko API, writes a script, runs it to test it,
# and leaves btc_tracker.py and btc_prices.csv in the workspace (~/hayula-output).
set -euo pipefail
hayula "Write btc_tracker.py: a Python script that fetches the Bitcoin price from the CoinGecko API \
and appends it with a timestamp to btc_prices.csv. Run it once to check that it works." "$@"
