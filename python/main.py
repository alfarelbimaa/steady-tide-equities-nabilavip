"""Steady Tide — conservative MPPM(gamma=10) paper-trading bot for predicted.gg.

Design: gamma=10 punishes variance ~ (gamma/2)*sigma^2, so the edge is a
small, steady, diversified long book, never leverage or lottery sizing.
- Target exposure is a single-digit fraction of equity, split across three
  liquid instruments, entered in six time-spaced tranches per symbol
  (every order tagged mf1.<commit8>.<n>).
- Each tranche is sliced into small chunks: the venue cancels or rejects
  larger market orders (volume_cap), and a cancelled chunk is retried
  once at half size instead of silently shrinking the tranche.
- A tranche is deferred while short-horizon momentum is sharply negative
  (do not catch a falling knife), but forced well before the deadline so
  the min-fills gate can never be missed.
- Take-profit trim when a position runs far above target; halve the book
  if equity draws down past a hard budget; flatten into the deadline so
  the final mark is cash, not overnight variance.
2026-12-22 news push: chip export-control bill hit Nasdaq futures
-1.1% premarket (NVDA ~-5%), 10Y yield >5%, PCE next morning; tech
weights cut (AAPL/MSFT), SPY kept, first tranche delayed 30m past
the open so bearish-engulfing/doji confirmation can defer entries,
flatten 15:45 ET. Stdlib only. Keys come from the environment, never from the repo.
"""
from __future__ import annotations
import json, os, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
KEY = os.environ["CT_API_KEY"]
COMMIT8 = os.environ["RACE_COMMIT8"].lower()
CONFIG = json.loads(os.environ["STEADY_TIDE_CONFIG"])  # symbols/weights/class/deadline
STATE_PATH = os.environ.get("BOT_STATE", "bot-state.json")
TRANCHES = 6
MAX_CHUNK_USD = 100.0  # venue volume_cap cancels/rejects larger market orders
TRANCHE_GAP_SEC = int(CONFIG.get("tranche_gap_sec", 1500))
POLL_SEC = 60

def log(msg):
    print(f"[{datetime.now(timezone.utc).isoformat()}] {msg}", flush=True)

def api(path, payload=None):
    req = urllib.request.Request(API + path,
        data=None if payload is None else json.dumps(payload).encode(),
        method="GET" if payload is None else "POST",
        headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json", "Accept": "application/json", "User-Agent": "steady-tide/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())

def external_price(symbol):
    """Best-effort reference price for the momentum filter only."""
    try:
        if CONFIG["asset_class"] == "crypto":
            url = f"https://api.coinbase.com/v2/prices/{symbol}/spot"
            req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "steady-tide/1.0"})
            with urllib.request.urlopen(req, timeout=15) as r:
                return float(json.loads(r.read().decode())["data"]["amount"])
        url = f"https://stooq.com/q/l/?s={symbol.lower()}.us&f=sd2t2ohlcv&h&e=csv"
        req = urllib.request.Request(url, headers={"User-Agent": "steady-tide/1.0"})
        with urllib.request.urlopen(req, timeout=15) as r:
            rows = r.read().decode().strip().splitlines()
        close = rows[1].split(",")[6]
        return float(close) if close not in ("N/D", "") else None
    except Exception as exc:
        log(f"price feed {symbol}: {exc}")
        return None

class Bot:
    def __init__(self):
        self.state = {"seq": 0, "tranches_done": {}, "next_tranche_at": 0, "peak_equity": 0.0,
                      "history": {}, "flattened": False, "halved": False}
        if os.path.exists(STATE_PATH):
            self.state.update(json.loads(open(STATE_PATH).read()))
    def save(self):
        tmp = STATE_PATH + ".tmp"
        open(tmp, "w").write(json.dumps(self.state))
        os.replace(tmp, STATE_PATH)
    def order(self, symbol, side, notional=None, qty=None):
        self.state["seq"] += 1
        cid = f"mf1.{COMMIT8}.{self.state['seq']}"
        body = {"client_order_id": cid, "symbol": symbol, "asset_class": CONFIG["asset_class"],
                "side": side, "type": "market", "time_in_force": "gtc"}
        if notional is not None: body["notional"] = f"{notional:.2f}"
        if qty is not None: body["qty"] = f"{qty:.6f}"
        try:
            res = api("/v1/orders", body)
            o = res.get("order", {})
            log(f"{side} {symbol} notional={notional} qty={qty} id={cid} status={o.get('status')} filled={o.get('filled_qty')}")
            self.save()
            return o
        except urllib.error.HTTPError as exc:
            log(f"order {cid} HTTP {exc.code}: {exc.read().decode(errors='replace')[:300]}")
            self.save()
            return None
    def order_chunked(self, symbol, notional):
        """Split a tranche into <=MAX_CHUNK_USD market orders (volume_cap),
        verify each fill, retry a rejected chunk once at half size."""
        import math
        chunks = max(1, math.ceil(notional / MAX_CHUNK_USD))
        size = notional / chunks
        filled = 0
        for i in range(chunks):
            o = self.order(symbol, "buy", notional=size)
            if o and o.get("id"):
                time.sleep(6)
                try:
                    chk = api(f"/v1/orders/{o['id']}")
                    st = (chk.get("order") or chk).get("status")
                except Exception:
                    st = o.get("status")
                log(f"chunk {symbol} {i+1}/{chunks} status={st}")
                if st == "filled":
                    filled += 1
                elif st in ("rejected", "cancelled"):
                    # A cancelled chunk (seen live at $187) must not
                    # silently shrink the tranche: retry once, half size.
                    log(f"chunk {symbol} {i+1}/{chunks} {st}: retrying at half size")
                    o2 = self.order(symbol, "buy", notional=size / 2)
                    if o2 and o2.get("id"): filled += 1
            if i + 1 < chunks: time.sleep(15)
        return filled > 0
    def momentum_ok(self, symbol, price):
        hist = self.state["history"].setdefault(symbol, [])
        if price: hist.append([time.time(), price]); del hist[:-120]
        old = [p for t, p in hist if time.time() - t >= 1500]
        if not old or not price: return True
        return (price - old[0]) / old[0] >= -0.004
    def run(self):
        deadline = datetime.fromisoformat(CONFIG["deadline"].replace("Z", "+00:00")).timestamp()
        weights = CONFIG["weights"]  # symbol -> target fraction of equity
        while True:
            now = time.time()
            try:
                acct = api("/v1/account")
                equity = float(acct["equity"])
                self.state["peak_equity"] = max(self.state["peak_equity"], equity)
                pos = {p["symbol"]: p for p in api("/v1/positions").get("items", [])}
                log(f"equity={equity:.2f} cash={acct.get('cash')} positions={ {k: v.get('qty') for k, v in pos.items()} }")
                # Flatten before the NYSE close (config flatten_at) so the
                # final mark is cash, not overnight variance; deadline-45m
                # is the fallback when no flatten_at is configured.
                flatten_at = CONFIG.get("flatten_at")
                flatten_ts = (datetime.fromisoformat(flatten_at.replace("Z", "+00:00")).timestamp()
                              if flatten_at else deadline - 2700)
                if now >= flatten_ts and not self.state["flattened"]:
                    for sym, p in pos.items():
                        q = float(p.get("qty") or 0)
                        if q > 0: self.order(sym, "sell", qty=q)
                    self.state["flattened"] = True; self.save()
                # Drawdown budget: halve once past -1.2% from peak.
                elif (not self.state["halved"] and self.state["peak_equity"] > 0
                      and equity < self.state["peak_equity"] * 0.988):
                    for sym, p in pos.items():
                        q = float(p.get("qty") or 0)
                        if q > 0: self.order(sym, "sell", qty=q / 2)
                    self.state["halved"] = True; self.save(); log("drawdown budget hit: book halved")
                # Tranche entries.
                elif now >= max(self.state["next_tranche_at"],
                                datetime.fromisoformat(CONFIG["start_after"].replace("Z", "+00:00")).timestamp()
                                if CONFIG.get("start_after") else 0):
                    pending = [s for s in weights if self.state["tranches_done"].get(s, 0) < TRANCHES]
                    if pending:
                        forced = now >= deadline - 6 * 3600
                        acted = False
                        for sym in pending:
                            price = external_price(sym)
                            if not forced and not self.momentum_ok(sym, price):
                                log(f"defer {sym}: negative momentum"); continue
                            notional = equity * weights[sym] / TRANCHES
                            if self.order_chunked(sym, notional):
                                self.state["tranches_done"][sym] = self.state["tranches_done"].get(sym, 0) + 1
                                acted = True
                        self.state["next_tranche_at"] = now + (TRANCHE_GAP_SEC if acted else 600)
                        self.save()
                    else:
                        # Take-profit trim: position far above target.
                        for sym, w in weights.items():
                            p = pos.get(sym); price = external_price(sym)
                            if not p or not price: continue
                            value = float(p.get("qty") or 0) * price
                            if value > equity * w * 1.4:
                                excess_qty = (value - equity * w) / price
                                self.order(sym, "sell", qty=excess_qty); log(f"trim {sym} to target")
                        self.state["next_tranche_at"] = now + 3600; self.save()
                if now >= deadline + 600:
                    log("deadline passed; bot exiting"); return
            except Exception as exc:
                log(f"tick error: {exc}")
            time.sleep(POLL_SEC)

if __name__ == "__main__":
    Bot().run()
