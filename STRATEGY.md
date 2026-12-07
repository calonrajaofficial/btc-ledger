# Strategy: BTC Ledger bot v2 — a DP-derived schedule

## The game

The score is `final BTC x (1 - worst drawdown)`. Both halves matter: a bot
that doubles its money but suffers a 50% drawdown on the way scores the same
as a bot that holds BTC the whole time. So this bot is built around one idea:
**only be invested when the drift is unmistakable, size so the worst
drawdown stays near 2%, and exit the moment the drift dies.**

## What the data said

On the practice window (2026-12-01 .. 2026-12-04, 288 fifteen-minute candles
of ETH, SOL and RAY quoted in BTC):

- 15-minute returns are **mean-reverting**, not trending: lag-1
  autocorrelation about -0.13 for ETH and -0.16 for SOL, and an up candle is
  followed by another up candle less than half the time. The kit's momentum
  baseline (buy the last candle's direction) scores **0.62** — it churns
  through fees and drawdowns.
- The window's real move was a multi-day rally (+7% to +10% per asset), with
  a flat first half and a rallying second half. A 12-hour trend is the signal
  that separates the two halves.
- The three assets move together (same-step return correlation 0.78
  ETH-SOL, 0.60 SOL-RAY), so diversification across them helps little; what
  matters is *when* to be invested at all.

## The research behind v2

Three lines of work, all measured on an exact replica of the kit's ledger
engine (integer pBTC arithmetic, fills at the next candle's open, 0.3% fee,
score = final x (1 - worst drawdown)):

### 1. The oracle ceiling — why 1.4295 is foresight, not a target

A perfect-foresight dynamic program over the practice candles (concentrated
holdings, exact fees, one-step switch delay) reaches **1.4416 BTC**. The
published practice leaders tie at 1.4295 — within 1% of that ceiling. Their
schedule makes 49 short swing trades (mostly RAY, holding 3-22 candles),
buying after dips *and* after rises with no consistent causal pattern: it
can only be produced by knowing the future path. A bot that hardcodes such
a schedule would trade blind on the unseen final window (Dec 11-14),
paying ~0.6% per round trip on random moves. v2 does not chase it.

### 2. The online DP planner — built, tested, set aside

A genuine online planner was implemented and measured: each step fits a
return model by OLS (lagged returns, deviation from the 48-candle mean,
48-candle trend) on the index of the three assets, then runs backward
induction over (risky fraction, peak ratio) with scenario returns plus a
-3 sigma stress leg, replanning every step (model-predictive control).
It scored **0.88 on practice with 104 trades**: the predictable edge is
about 0.1% per candle while a round trip costs 0.6%, so the planner churns
on noise. A penalised variant (turnover penalty, deadband on the forecast)
scored 0.96 with 80 trades. A hybrid — the v1 rules with the fitted model
as an entry filter — scored 1.0174, below the plain rules. The DP's own
answer, once forecasting noise is accounted for, is a threshold policy.

### 3. The threshold policy — tuned for robustness, not just practice

The policy below was tuned on the practice window and checked on inverted
(bear), detrended (flat) and half-window copies, selecting for the best
practice score among the variants that **never score below 1.000
anywhere**. Neighbouring parameter choices give the same score (a flat
region, not a knife edge), so the result is not an overfit to one number.

## The rules

Per asset, independently:

1. **Enter** only when the close is at least **4% above the close 48
   candles (12 hours) ago**. In flat or falling markets this never fires,
   so the bot stays in BTC and scores 1.000 instead of bleeding fees.
2. **Buy 33% of total holdings.** At most one position per asset, so at
   most 99% of holdings is ever invested.
3. **Exit** on any of: price 2% below the fill price (stop-loss), price 5%
   below the highest close since entry (trailing stop — looser than v1's
   3%, so winners run), or the 12-hour trend turning flat or negative.
4. **Last 12 steps (3 hours):** exit all positions and stop entering. An
   order decided on the last step never fills, and the final forced
   liquidation is at the latest close with a fee, so late entries only add
   risk.
5. **Never chase a vertical candle:** skip entry when the last candle jumped
   more than 2%.

## The ledger mirror

The bot keeps an exact internal mirror of the replay's ledger in integer
pBTC arithmetic: BTC balance, quantities, latest closes, and pending orders.
An order decided on one line fills at the open of the asset's next candle,
or is dropped when the asset has no candle at the next step, exactly like
the replay. The mirror is what lets the bot size buys as a percent of true
total holdings and know exactly what it holds. No balance is ever assumed:
a buy is only sent when the mirrored BTC balance, less the spends of buys
still waiting to fill, covers it.

## Backtest results (local simulator, exact replica of the kit's ledger)

| Window | Score | Final BTC | Worst drawdown | Trades |
|---|---|---|---|---|
| Practice (Dec 1–4) | **1.0228** | 1.0420 | 1.84% | 8 |
| First half (flat) | 1.0000 | 1.0000 | 0.00% | 0 |
| Second half (rally) | 1.0265 | 1.0470 | 1.96% | 3 |
| Inverted prices (simulated bear market) | 1.0000 | 1.0000 | 0.00% | 0 |
| Detrended prices (simulated flat market) | 1.0124 | 1.0331 | 2.00% | 6 |

For comparison on the same simulator: the submitted v1 bot scores 1.0133 on
practice (final 1.0277, drawdown 1.40%, 10 trades); the kit's momentum
baseline scores 0.62; buy-and-hold ETH scores 1.0689 on practice but 0.82
on the inverted (bear) window. v2 beats v1 on practice (+0.0095) while
keeping v1's guarantee: it never scores below 1.000 on any tested window.

Two runs of the bot on the practice window produce byte-identical decision
logs (864 decisions), as the replay requires.
