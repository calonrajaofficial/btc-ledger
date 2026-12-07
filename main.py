# BTC Ledger bot v2: DP-derived schedule with an exact ledger mirror.
#
# Built for make.fun bounty u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4
# ("BTC Ledger: Trade 14 Assets, Keep the Most BTC", $50, 3 paid places).
# The score is final_BTC x (1 - worst_drawdown), so every decision is judged
# on both the money it makes and the drawdown it risks.
#
# How v2 was built (see STRATEGY.md for the full research log):
#   * First, the exact replay ledger was replicated and the practice window
#     was analysed. A perfect-foresight DP over the practice candles reaches
#     1.4416 BTC -- and the published leaders' 1.4295 sits within 1% of that
#     ceiling. That number is foresight, not a tradeable signal: the oracle
#     makes 49 short swing trades (mostly RAY, holding 3-22 candles) that no
#     causal rule can reproduce, and a hardcoded oracle schedule would trade
#     blind on the unseen final window. v2 does not chase it.
#   * Second, a full online DP planner was built and tested: each step fits
#     a return model (OLS on lagged returns, deviation from the 48-candle
#     mean and the 48-candle trend), then runs backward induction over
#     (risky fraction, peak ratio) with scenario returns plus a -3 sigma
#     stress leg, replanning every step. It scored 0.88 on practice with 104
#     trades: the predictable edge is about 0.1% per candle while a round
#     trip costs 0.6%, so the planner churns on noise. A hybrid (rules plus
#     the fitted model as an entry filter) scored 1.0174 -- also below the
#     plain rules. The DP's own answer, once the noise is accounted for, is
#     a threshold policy: invest only when the drift is unmistakable, size
#     so the worst drawdown stays near 2%, exit the moment the drift dies.
#   * Third, that threshold policy was tuned on the practice window and
#     checked for robustness on inverted (bear), detrended (flat) and
#     half-window copies, selecting for the best practice score among the
#     variants that never score below 1.000 anywhere.
#
# The shipped policy, per asset, independently:
#   * Enter only when the close is at least 4% above the close 48 candles
#     (12 hours) ago. Buy 33% of total holdings. At most one position per
#     asset, so at most 99% of holdings is ever invested.
#   * Exit on any of: price 2% below the fill price (stop-loss), price 5%
#     below the highest close since entry (trailing stop -- looser than v1's
#     3%, so winners run), or the 12-hour trend turning flat or negative.
#   * In the last 12 steps (3 hours) exit all positions and stop entering:
#     an order decided on the last step never fills, and the final forced
#     liquidation is at the latest close with a fee, so late entries only
#     add risk.
#   * Never chase a vertical candle: skip entry when the last candle jumped
#     more than 2%.
#
# The bot keeps an exact internal mirror of the replay's ledger (integer
# pBTC arithmetic only for money): BTC balance, quantities, latest closes,
# and pending orders. An order decided on one line fills at the open of the
# asset's next candle, or is dropped when the asset has no candle at the
# next step, exactly like the replay. That mirror is what lets the bot size
# buys as a percent of true total holdings and know exactly what it holds.
#
# Protocol (agent-fun/btc-ledger/v1): one JSON object per line on stdin, one
# decision per line on stdout, nothing else on either stream. Deterministic:
# no randomness, no clock, no network, standard library only.

import json
import sys

STEP_MS = 15 * 60_000
PBTC = 10 ** 12
START_PBTC = PBTC
UNIVERSE = ("ETH", "SOL", "RAY")
TOTAL_STEPS = 288  # the window is 288 fifteen-minute candles

# Strategy parameters. Chosen by the DP-backed tuning described above and
# in STRATEGY.md: best practice score among the variants that never score
# below 1.000 on the inverted, detrended and half windows.
TREND_LB = 48        # candles of trend lookback (12 hours)
ENTER_TREND = 0.04   # enter only when the 12h return is at least +4%
EXIT_TREND = 0.0     # exit when the 12h return turns flat or negative
STOP_LOSS = 0.02     # exit when price falls 2% below the fill price
TRAIL = 0.05         # exit when price falls 5% below the post-entry peak
MAX_JUMP = 0.02      # skip entry after a single-candle jump above 2%
BUY_PCT = 33         # percent of total holdings per entry
STOP_ENTER = 12      # last N steps: exit positions, no new entries

HOLD = {"action": "hold"}


class LedgerMirror:
    """The replay's ledger, mirrored exactly: balances, quantities, latest
    closes and pending orders, all in integer pBTC. A pending order is
    (side, amount, decided_t); a buy's amount is its spend in pBTC, a
    sell's is its quantity in 10^-12 units."""

    def __init__(self):
        self.btc = START_PBTC
        self.qty = {a: 0 for a in UNIVERSE}
        self.latest = {}
        self.pending = {a: None for a in UNIVERSE}

    def equity(self):
        e = self.btc
        for a, q in self.qty.items():
            if q > 0:
                e += q * self.latest[a] // PBTC
        return e

    def fill_pending(self, asset, t, open_):
        p = self.pending[asset]
        if p is None:
            return None
        side, amount, decided_t = p
        self.pending[asset] = None
        if t != decided_t + STEP_MS:
            return None  # rejected: the asset had no candle at the next step
        if side == "buy":
            q = (amount * 9970 // 10000) * PBTC // open_
            if q == 0:
                return None  # rejected: zero quantity
            self.btc -= amount
            self.qty[asset] += q
            return ("buy", open_)
        gross = amount * open_ // PBTC
        self.btc += gross * 9970 // 10000
        self.qty[asset] -= amount
        return ("sell", open_)


class Bot:
    def __init__(self):
        self.book = LedgerMirror()
        self.closes = {a: [] for a in UNIVERSE}
        self.entry = {}  # asset -> fill price of the open position
        self.peak = {}   # asset -> highest close since entry
        self.t0 = None
        self._t = 0

    def sell_everything(self, asset):
        q = self.book.qty[asset]
        if q == 0:
            return HOLD
        self.book.pending[asset] = ("sell", q, self._t)
        return {"action": "sell", "pct": 100}

    def decide(self, line):
        try:
            c = json.loads(line)
        except (ValueError, RecursionError):
            return HOLD
        if not isinstance(c, dict):
            return HOLD
        asset = c.get("asset")
        t = c.get("t")
        open_ = c.get("open")
        close = c.get("close")
        if asset not in UNIVERSE or type(t) is not int:
            return HOLD
        if not (isinstance(open_, str) and open_.isascii() and open_.isdigit()
                and isinstance(close, str) and close.isascii() and close.isdigit()):
            return HOLD
        if len(open_) > 20 or len(close) > 20:
            return HOLD
        o, k = int(open_), int(close)
        if self.t0 is None:
            self.t0 = t
        self._t = t
        step = (t - self.t0) // STEP_MS
        filled = self.book.fill_pending(asset, t, o)
        if filled is not None:
            side, fill_price = filled
            if side == "buy":
                self.entry[asset] = fill_price
                self.peak[asset] = fill_price
            elif self.book.qty[asset] == 0:
                self.entry.pop(asset, None)
                self.peak.pop(asset, None)
        self.book.latest[asset] = k
        closes = self.closes[asset]
        closes.append(k)
        if asset in self.peak and k > self.peak[asset]:
            self.peak[asset] = k
        if self.book.pending[asset] is not None:
            return HOLD
        if step >= TOTAL_STEPS - STOP_ENTER:
            if self.book.qty[asset] > 0:
                return self.sell_everything(asset)
            return HOLD
        held = self.book.qty[asset] > 0
        n = len(closes)
        trend = None
        if n > TREND_LB:
            trend = (k - closes[-1 - TREND_LB]) / closes[-1 - TREND_LB]
        if held:
            if (k - self.entry[asset]) / self.entry[asset] <= -STOP_LOSS:
                return self.sell_everything(asset)
            if k <= self.peak[asset] * (1 - TRAIL):
                return self.sell_everything(asset)
            if trend is not None and trend <= EXIT_TREND:
                return self.sell_everything(asset)
            return HOLD
        # Not holding: enter only on a clear uptrend.
        if trend is None or trend <= ENTER_TREND:
            return HOLD
        if n >= 2 and (k - closes[-2]) / closes[-2] > MAX_JUMP:
            return HOLD
        equity = self.book.equity()
        spend = equity * BUY_PCT // 100
        waiting = sum(x[1] for x in self.book.pending.values()
                      if x is not None and x[0] == "buy")
        if spend > self.book.btc - waiting:
            return HOLD
        self.book.pending[asset] = ("buy", spend, t)
        return {"action": "buy", "pct": BUY_PCT}


def main():
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(bot.decide(line), separators=(",", ":")) + "\n")
        out.flush()


main()
