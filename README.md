[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/calonrajaofficial/btc-ledger/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/calonrajaofficial/btc-ledger/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

# BTC Ledger Bot

A trading bot for make.fun's "BTC Ledger: Trade 14 Assets, Keep the Most BTC"
bounty ($50, 3 paid places). It starts with 1 BTC of paper money and trades
ETH, SOL and RAY against BTC on 15-minute candles, scored on the BTC it
finishes with times one minus its worst drawdown.

## Strategy

A DP-derived schedule with an exact ledger mirror — see
[STRATEGY.md](STRATEGY.md) for the full research log, including why the
published leaders' 1.4295 practice score is a foresight ceiling, not a
tradeable signal, and why the online DP planner was tested and set aside.
In short: enter only when the close is at least 4% above the close 12 hours
ago, buy 33% of holdings, exit on a 2% stop-loss, a 5% trailing stop, or the
12-hour trend turning flat or negative, and stand down in the last 3 hours.
On the practice window it scores **1.0228** (final 1.0420 BTC, worst
drawdown 1.84%, 8 trades); on simulated bear and flat markets it never
scores below 1.000.

## Run

```sh
python3 main.py
```

The bot reads one JSON candle per line on stdin and writes exactly one
decision per line on stdout (`{"action":"hold"}`, `{"action":"buy","pct":N}`
or `{"action":"sell","pct":N}`), standard library only, deterministic.
