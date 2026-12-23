---
name: quant-backtesting
description: "Backtest algorithmic trading strategies with realistic fees, slippage, walk-forward validation, and strict risk limits."
---

# Quantitative Backtesting Workflow

1. **Eliminate Bias:** Shift signals properly so decisions at bar `t` use only data available at or before `t` (no lookahead bias). Account for survivorship bias, missing candles, and UTC timestamp alignment.
2. **Model Real Costs:** Include maker/taker fees, bid-ask spread, slippage, and funding/borrow rates when simulating perpetuals or leverage—never evaluate gross returns alone.
3. **Validate Out-of-Sample:** Use walk-forward splits (rolling train/test windows) and report Sharpe, Sortino, max drawdown, win rate, profit factor, trade count, and turnover.
4. **Exchange Safety Guards:** When integrating live/paper exchanges (e.g., `ccxt`), enforce rate limits, symbol normalization, idempotent client order IDs, max position/daily-loss caps, and a kill switch. Run paper/testnet mode first.
