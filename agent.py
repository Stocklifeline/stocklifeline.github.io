"""
Lifeline: an AI trader that lives on its money. Paper trading on the real market.

    python agent.py            trade until the market closes (waits for the open if it's early)
    python agent.py --status   print how it's doing and rebuild the dashboard

Its money is its health. Health = money / LIFELINE. The less health it has, the smaller it bets.
If health hits DEATH_LINE it sells everything and never trades again.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import config
import dashboard
from broker import Alpaca, AlpacaError
from news import NewsDesk
import timemachine
import congress
import live
import modes

ET = ZoneInfo("America/New_York")


def parse_t(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def hm(s):
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def mins_since_open(dt_et):
    return dt_et.hour * 60 + dt_et.minute - 570  # 9:30 = 570


def new_state():
    return {"alive": True, "born": None, "died": None, "cash": float(config.LIFELINE),
            "open": {}, "trades": [], "curve": [], "days": {}, "day": {}, "log": [], "news_cache": {},
            "prices": {}, "lifeline": float(config.LIFELINE), "death_line": config.DEATH_LINE}


def load_state():
    if os.path.exists(config.STATE_FILE):
        with open(config.STATE_FILE) as f:
            return json.load(f)
    return new_state()


def save_state(state):
    tmp = config.STATE_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, separators=(",", ":"))
    os.replace(tmp, config.STATE_FILE)


class Trader:
    def __init__(self, state, broker):
        self.s, self.b = state, broker
        self.news = NewsDesk(broker, state)
        self.minute = {}     # sym -> list of today's 1-min bars
        self.avg_vol = {}    # sym -> average daily volume (last 20 days)
        self.hist = {}       # sym -> Time Machine history (past sessions + results)
        self.pooled_results = []
        self.last_news = self.last_scan = self.last_curve = self.last_sync = 0.0
        self.now = datetime.now(ET)
        self.close_min = 390  # minutes after 9:30 that the market closes (less on half days)

    def flatten_min(self):
        return min(hm(config.FLATTEN_AT) - 570, self.close_min - 10)

    def last_entry_min(self):
        return min(hm(config.NO_NEW_TRADES_AFTER) - 570, self.close_min - 90)

    # ---------------------------------------------------------------- helpers
    def log(self, kind, text):
        e = {"t": self.now.strftime("%Y-%m-%d %H:%M"), "kind": kind, "text": text}
        self.s["log"] = (self.s["log"] + [e])[-400:]
        print(f"[{e['t']}] {kind.upper():6} {text}", flush=True)

    def price(self, sym):
        return self.s["prices"].get(sym) or (self.s["open"].get(f"day:{sym}") or
                                             self.s["open"].get(f"swing:{sym}") or {}).get("entry", 0)

    def equity(self):
        return self.s["cash"] + sum(p["qty"] * self.price(p["sym"]) for p in self.s["open"].values())

    def health(self):
        return self.equity() / self.s["lifeline"]

    def caution(self):
        """1.0 at full health, shrinking to 0 at the death line. Never more than 1.0, even when winning."""
        room = (self.health() - self.s["death_line"]) / (1 - self.s["death_line"])
        peak = max(self.s.get("peak", self.s["lifeline"]), self.equity())
        dd = 1 - self.equity() / peak   # how far below its best it is
        dd_factor = max(0.5, 1 - 0.5 * dd / config.DRAWDOWN_HALF_AT)
        return max(0.0, min(1.0, room, dd_factor))

    def mood(self):
        h = self.health()
        return ("Thriving" if h >= 1.1 else "Healthy" if h >= 1.0 else "Hurt" if h >= .85
                else "Wounded" if h >= .7 else "Critical")

    # ---------------------------------------------------------------- data
    def today_open_utc(self):
        return self.now.replace(hour=9, minute=30, second=0, microsecond=0).astimezone(timezone.utc)

    def update_minute_bars(self, syms):
        if not syms:
            return
        starts = []
        for s in syms:
            bs = self.minute.get(s)
            starts.append(parse_t(bs[-1]["t"]) if bs else self.today_open_utc())
        start = min(starts).strftime("%Y-%m-%dT%H:%M:%SZ")
        got = self.b.bars(syms, "1Min", start)
        for s, bs in got.items():
            have = {b["t"]: i for i, b in enumerate(self.minute.setdefault(s, []))}
            for b in bs:
                if b["t"] in have:
                    self.minute[s][have[b["t"]]] = b
                else:
                    self.minute[s].append(b)
            self.minute[s].sort(key=lambda b: b["t"])

    def load_avg_volume(self, syms):
        need = [s for s in syms if s not in self.avg_vol]
        if not need:
            return
        start = (self.now - timedelta(days=40)).strftime("%Y-%m-%d")
        end = self.today_open_utc().strftime("%Y-%m-%dT%H:%M:%SZ")
        for s, bs in self.b.bars(need, "1Day", start, end).items():
            vols = [b["v"] for b in bs[-20:]]
            self.avg_vol[s] = sum(vols) / len(vols) if vols else 0
        for s in need:
            self.avg_vol.setdefault(s, 0)

    def snapshot(self, sym):
        """Opening range, VWAP and relative volume for a stock today."""
        bs = self.minute.get(sym) or []
        if len(bs) < 5:
            return None
        rng = [b for b in bs if mins_since_open(parse_t(b["t"]).astimezone(ET)) < config.OPENING_RANGE_MIN]
        if len(rng) < 3:
            return None
        vol = sum(b["v"] for b in bs)
        vwap = sum(b.get("vw", b["c"]) * b["v"] for b in bs) / vol if vol else bs[-1]["c"]
        elapsed = max(0.05, min(1.0, mins_since_open(self.now) / 390))
        rvol = vol / (self.avg_vol.get(sym, 0) * elapsed) if self.avg_vol.get(sym) else 0
        return {"or_high": max(b["h"] for b in rng), "or_low": min(b["l"] for b in rng),
                "vwap": vwap, "rvol": rvol, "close": bs[-1]["c"], "bar_t": bs[-1]["t"]}

    # ---------------------------------------------------------------- day setup & scanning
    def start_day(self):
        today = self.now.strftime("%Y-%m-%d")
        if self.s["day"].get("date") == today:
            return
        if not self.s["born"]:
            self.s["born"] = today
            self.log("birth", f"Started with ${self.s['lifeline']:,.2f}. Stops for good if it falls to "
                              f"${self.s['lifeline'] * self.s['death_line']:,.2f}.")
        self.s["day"] = {"date": today, "start_equity": self.equity(), "traded": [], "halted": False,
                         "swing_done": False, "watch": list(config.DAY_WATCHLIST), "scanned": {},
                         "weak_logged": 0}
        self.s["days"].setdefault(today, {"start": round(self.equity(), 2), "end": None, "pnl": 0.0})
        if config.CONGRESS_ENABLED:
            self.congress_picks()
        self.log("status", f"New day. ${self.equity():,.2f} ({self.health() - 1:+.1%} all-time). "
                           f"Bet size: {self.caution():.0%} of normal.")

    def congress_picks(self):
        """Reads new Congress trade disclosures and watches (never blindly buys) what members bought."""
        try:
            congress.refresh(self.s, self.log)
        except Exception as e:
            self.log("error", f"Congress tracker failed: {e}")
            return
        day, added = self.s["day"], []
        picks = [p for p in congress.recent_buys(self.s, config.CONGRESS_WATCH_DAYS) if p[0] not in day["watch"]]
        prices = self.b.latest_prices([p[0] for p in picks[:15]]) if picks else {}
        for tk, n, members in picks[:15]:
            if len(added) >= config.CONGRESS_MAX_WATCH:
                break
            if prices.get(tk, 0) < config.MIN_PRICE or not self.b.tradable(tk):
                continue
            who = members[0] + (f" +{len(members) - 1} more" if len(members) > 1 else "")
            day["watch"].append(tk)
            day["scanned"][tk] = f"Congress: bought by {who}"
            added.append(f"{tk} ({who})")
        if added:
            self.log("congress", "Watching stocks Congress members recently disclosed buying: " + ", ".join(added)
                     + ". Their filings are weeks late, so it only trades these if its own rules fire.")

    def scan_market(self):
        """Hunts for stocks where big money is moving today: most active + biggest gainers."""
        day = self.s["day"]
        scanned = lambda: sum(1 for v in day["scanned"].values() if not v.startswith("Congress"))
        if scanned() >= config.MAX_SCANNED:
            return
        try:
            gainers = {s: (pct, px) for s, pct, px in self.b.movers(50)}
            active = self.b.most_active(100)
        except AlpacaError as e:
            self.log("think", f"Market scan failed: {e}")
            return
        cands = [s for s in dict.fromkeys(list(gainers) + active)
                 if s not in day["watch"] and s.isalpha() and len(s) <= 5]
        prices = self.b.latest_prices(cands) if cands else {}
        added = []
        for s in cands:
            if scanned() >= config.MAX_SCANNED:
                break
            if prices.get(s, 0) < config.MIN_PRICE or not self.b.tradable(s):
                continue
            pct = gainers.get(s, (None,))[0]
            if pct is not None and pct > 25:   # already up 25%+: too late, too wild
                continue
            why = (f"up {pct:.1f}% today" if pct is not None else "") + \
                  (" and " if pct is not None and s in active else "") + ("one of the most traded stocks" if s in active else "")
            day["watch"].append(s)
            day["scanned"][s] = why
            added.append(f"{s} ({why})")
        if added:
            self.log("scan", "Added to watchlist: " + ", ".join(added))

    # ---------------------------------------------------------------- trading
    def open_trade(self, kind, sym, dollars, price, why, stop=None, target=None, news=None, levels=None, odds=None):
        qty = round(dollars / price, 4)
        if qty * price < 5:
            return False
        try:
            fill = self.b.market_order(sym, "buy", qty)
        except AlpacaError as e:
            self.log("error", f"Buy {sym} failed: {e}")
            return False
        if not fill:
            self.log("error", f"Buy {sym} didn't fill.")
            return False
        q, px = fill
        if stop is not None:
            dist = max(price - stop, px * 0.002)
            stop, target = px - dist, px + dist * config.REWARD_RISK
        self.s["cash"] -= q * px
        self.s["open"][f"{kind}:{sym}"] = {
            "kind": kind, "sym": sym, "qty": q, "entry": px, "entry_time": self.now.strftime("%Y-%m-%d %H:%M"),
            "stop": stop, "target": target, "init_stop": stop, "why": why, "news": news or [],
            "levels": levels or {}, "breakeven": False, "odds": odds}
        self.s["prices"][sym] = px
        label = "Day trade" if kind == "day" else "Long hold"
        risk = f" Stop ${stop:.2f}, target ${target:.2f}." if stop else ""
        self.log("buy", f"{label}: bought {q:g} {sym} at ${px:.2f} (${q * px:,.2f}). {why}{risk}")
        return True

    def close_trade(self, key, reason):
        p = self.s["open"][key]
        try:
            fill = self.b.market_order(p["sym"], "sell", p["qty"])
        except AlpacaError as e:
            self.log("error", f"Sell {p['sym']} failed: {e}. Will retry.")
            return False
        if not fill:
            self.log("error", f"Sell {p['sym']} didn't fill. Will retry.")
            return False
        q, px = fill
        if q < p["qty"] - 1e-6:   # partial fill: keep the rest open
            p["qty"] -= q
            self.s["cash"] += q * px
            return False
        self.s["cash"] += q * px
        pnl = (px - p["entry"]) * q
        risk = (p["entry"] - p["init_stop"]) * q if p.get("init_stop") else None
        t = {"id": len(self.s["trades"]) + 1, "kind": p["kind"], "sym": p["sym"], "qty": q,
             "entry": round(p["entry"], 4), "exit": round(px, 4), "entry_time": p["entry_time"],
             "exit_time": self.now.strftime("%Y-%m-%d %H:%M"), "pnl": round(pnl, 2),
             "pnl_pct": round((px / p["entry"] - 1) * 100, 2), "r": round(pnl / risk, 2) if risk else None,
             "why_in": p["why"], "why_out": reason, "news": p["news"], "levels": p["levels"],
             "stop": p.get("init_stop"), "target": p.get("target"), "odds": p.get("odds"),
             "chart": self.trade_chart(p)}
        self.s["trades"].append(t)
        del self.s["open"][key]
        d = self.s["days"].setdefault(self.now.strftime("%Y-%m-%d"), {"start": None, "end": None, "pnl": 0.0})
        d["pnl"] = round(d["pnl"] + pnl, 2)
        if p["kind"] == "day" and t["r"] is not None:
            self.learn(p["sym"], t["r"], int(p["entry_time"][11:13]))
        self.log("win" if pnl >= 0 else "loss",
                 f"Sold {p['sym']} at ${px:.2f}: {'+' if pnl >= 0 else '-'}${abs(pnl):,.2f} "
                 f"({t['pnl_pct']:+.2f}%). {reason}")
        self.add_curve(force=True)
        return True

    def trade_chart(self, p):
        try:
            if p["kind"] == "day":
                bs = self.minute.get(p["sym"]) or []
                step = max(1, len(bs) // 200)
                return {"unit": "min", "pts": [[parse_t(b["t"]).astimezone(ET).strftime("%H:%M"), b["c"]]
                                               for b in bs[::step]]}
            start = (datetime.strptime(p["entry_time"][:10], "%Y-%m-%d") - timedelta(days=60)).strftime("%Y-%m-%d")
            bs = self.b.bars([p["sym"]], "1Day", start).get(p["sym"], [])
            return {"unit": "day", "pts": [[b["t"][:10], b["c"]] for b in bs]}
        except Exception:
            return {"unit": "min", "pts": []}

    # ---------------------------------------------------------------- learning from its own trades
    def learn(self, sym, r, hour):
        """Remembers how each stock and each hour of the day has gone for it, and benches what keeps losing."""
        mem = self.s.setdefault("learn", {"stocks": {}, "hours": {}, "bench": {}})
        rs = mem["stocks"].setdefault(sym, [])
        rs.append(r)
        del rs[:-10]
        hs = mem["hours"].setdefault(str(hour), [])
        hs.append(r)
        del hs[:-30]
        streak = len(rs) >= config.LEARN_LOSS_STREAK and all(x < 0 for x in rs[-config.LEARN_LOSS_STREAK:])
        slump = len(rs) >= 5 and sum(rs[-5:]) / 5 < config.LEARN_MIN_AVG_R
        if streak or slump:
            until = (self.now + timedelta(days=config.LEARN_BENCH_DAYS)).strftime("%Y-%m-%d")
            mem["bench"][sym] = until
            why = (f"lost {config.LEARN_LOSS_STREAK} trades in a row" if streak
                   else f"averaged {sum(rs[-5:]) / 5:+.2f}R over its last 5 trades")
            rs.clear()   # fresh start when it comes back
            self.log("learn", f"Learned: {sym} {why} for me. Benching it until {until}, then giving it another chance.")

    def benched(self, sym):
        return self.s.get("learn", {}).get("bench", {}).get(sym, "") > self.now.strftime("%Y-%m-%d")

    def bad_hour(self, hour):
        hs = self.s.get("learn", {}).get("hours", {}).get(str(hour), [])
        return len(hs) >= config.LEARN_HOUR_MIN_TRADES and sum(hs) / len(hs) < config.LEARN_MIN_AVG_R

    def manage_positions(self, minute):
        for key, p in list(self.s["open"].items()):
            px = self.s["prices"].get(p["sym"])
            if not px:
                continue
            reason = None
            if p["kind"] == "day":
                if not p["breakeven"] and px >= p["entry"] + (p["entry"] - p["init_stop"]):
                    p["stop"], p["breakeven"] = max(p["stop"], p["entry"]), True
                    self.log("think", f"{p['sym']} is up 1x its risk. Moved stop to breakeven: this trade can't lose now.")
                ns, arts = self.news.for_symbol(p["sym"], hours=2)
                if p["entry_time"][:10] != self.now.strftime("%Y-%m-%d"):
                    reason = "Was left open overnight by accident (bot was offline). Closing it."
                elif px <= p["stop"]:
                    reason = ("Fell back to breakeven, got out even." if p["breakeven"]
                              else f"Hit stop loss ${p['stop']:.2f}: the breakout failed, cut it small.")
                elif px >= p["target"]:
                    reason = f"Hit target ${p['target']:.2f}: took the {config.REWARD_RISK:g}x profit."
                elif minute >= self.flatten_min():
                    reason = "End of day: day trades never stay open overnight."
                elif ns <= -2:
                    reason = f"Bad news hit: \"{arts[0]['headline']}\". Got out before it gets worse."
            else:
                if px <= p["entry"] * (1 - config.SWING_STOP):
                    reason = f"Long hold fell {config.SWING_STOP:.0%} below what I paid. Stop loss."
                    self.s.setdefault("cooldown", {})[p["sym"]] = (self.now + timedelta(days=10)).strftime("%Y-%m-%d")
            if reason:
                self.close_trade(key, reason)

    def look_for_day_trades(self, minute):
        day = self.s["day"]
        open_day = [p for p in self.s["open"].values() if p["kind"] == "day"]
        if (day["halted"] or minute < config.OPENING_RANGE_MIN or minute > self.last_entry_min()
                or len(open_day) >= config.MAX_OPEN_DAY or day.get("n_trades", 0) >= config.MAX_DAY_TRADES
                or self.caution() <= 0):
            return
        spy = self.snapshot("SPY")
        if config.MARKET_FILTER and spy and spy["close"] < spy["vwap"] * (1 - config.MARKET_FILTER_MARGIN):
            if time.time() - day["weak_logged"] > 1800:
                day["weak_logged"] = time.time()
                self.log("think", "Overall market (SPY) is clearly below its average price for the day. Not buying into weakness.")
            return
        if self.bad_hour(self.now.hour):
            if not day.get(f"badhour{self.now.hour}"):
                day[f"badhour{self.now.hour}"] = True
                hs = self.s["learn"]["hours"][str(self.now.hour)]
                self.log("learn", f"Learned: my trades started in the {self.now.hour % 12 or 12}"
                                  f"{'am' if self.now.hour < 12 else 'pm'} hour have averaged "
                                  f"{sum(hs) / len(hs):+.2f}R over {len(hs)} trades. Sitting this hour out.")
            return
        cands = []
        for sym in day["watch"]:
            if f"day:{sym}" in self.s["open"] or self.benched(sym):
                continue
            b5 = timemachine.to_5min(self.minute.get(sym) or [], self.now)
            if not b5:
                continue
            sig = None
            for s in timemachine.signals(b5, len(b5) - 1):
                key = f"{sym}/{s['setup']}"
                if key in day["traded"]:
                    continue
                if (s["target"] - s["entry"]) / s["entry"] < config.MIN_TARGET_PCT:
                    continue
                sig = s
                break
            if not sig:
                continue
            key = f"{sym}/{sig['setup']}"
            snap = self.snapshot(sym)
            if not snap or snap["rvol"] < config.MIN_RVOL:
                continue
            ns, arts = self.news.for_symbol(sym)
            if ns < 0:
                continue
            # --- Time Machine: does this exact setup actually work on this stock lately?
            ok, st, scope, tm_text = timemachine.verdict(self.hist_stats(sym, sig["setup"]),
                                                         timemachine.summarize(self.pooled_results, sig["setup"]),
                                                         sig["name"])
            if not ok:
                self.log("think", f"Time Machine said no to {sym}'s {sig['name']}. {tm_text}")
                day["traded"].append(key)   # one look per setup per stock per day, same as in the history test
                continue
            mc = timemachine.monte_carlo(self.hist.get(sym, {}).get("sessions", {}), timemachine.minute_of(b5[-1]["t"]),
                                         sig["entry"], sig["stop"], sig["target"], runs=config.TM_SIM_RUNS)
            cands.append((snap["rvol"] + ns + st["avg_r"], sym, sig, snap, ns, arts,
                          {"history": st, "scope": scope, "text": tm_text, "sim": mc}))
        cands.sort(key=lambda x: x[0], reverse=True)
        slots = config.MAX_OPEN_DAY - len(open_day)
        for _, sym, sig, snap, ns, arts, odds in cands:
            if len([p for p in self.s["open"].values() if p["kind"] == "day"]) >= config.MAX_OPEN_DAY:
                break
            eq = self.equity()
            # --- don't double up: skip stocks that move in lockstep with one it already holds
            twin = next((p["sym"] for p in self.s["open"].values() if p["kind"] == "day"
                         and self.correlation(sym, p["sym"]) >= config.MAX_CORRELATION), None)
            if twin:
                self.log("think", f"Skipped {sym}: it moves almost exactly like {twin}, which I already hold. "
                                  f"That would be one big bet, not two.")
                day["traded"].append(f"{sym}/{sig['setup']}")
                continue
            # --- daily risk budget: all open stops together can't push today past the loss limit
            budget = self.risk_budget_left()
            risk_dollars = eq * config.RISK_PER_TRADE * self.caution() * (1.25 if ns >= 2 else 1.0)
            if budget < risk_dollars * 0.5:
                if not day.get("budget_logged"):
                    day["budget_logged"] = True
                    self.log("think", f"Risk budget for today is used up (${budget:,.2f} left). No new trades "
                                      f"until some open ones finish.")
                break
            risk_dollars = min(risk_dollars, budget)
            per_share = sig["entry"] - sig["stop"]
            spendable = self.s["cash"] - eq * config.CASH_RESERVE   # always keep a cash cushion
            dollars = min(risk_dollars / per_share * sig["entry"], eq * config.MAX_POSITION, spendable)
            news_txt = (f" News is positive ({ns:+d}): \"{arts[0]['headline']}\"." if ns > 0 and arts
                        else " No bad news.")
            sim = odds["sim"]
            sim_txt = (f" Simulation (2,000 replays of today): target first {sim['target_pct']}%, stop first "
                       f"{sim['stop_pct']}%." if sim else "")
            budget_txt = f" Risking ${min(dollars / sig['entry'] * per_share, risk_dollars):,.2f} of today's ${budget:,.2f} risk budget."
            why = (f"{sig['desc']} on {snap['rvol']:.1f}x normal volume (big money moving it), above VWAP "
                   f"${sig['vwap']:.2f}.{news_txt} {odds['text']}{sim_txt}{budget_txt}")
            levels = {"or_high": sig["or_high"], "or_low": sig["or_low"], "vwap": round(sig["vwap"], 4)}
            if self.open_trade("day", sym, dollars, self.price(sym) or sig["entry"], why, stop=sig["stop"],
                               news=[{"h": a["headline"], "s": a["score"], "u": a["url"]} for a in arts[:3]],
                               levels=levels, odds=odds):
                day["traded"].append(f"{sym}/{sig['setup']}")
                day["n_trades"] = day.get("n_trades", 0) + 1

    # ---------------------------------------------------------------- Time Machine history
    def load_history(self, syms):
        need = [s for s in syms if s not in self.hist]
        if not need:
            return
        start = (self.now - timedelta(days=int(config.TM_LOOKBACK_DAYS * 1.5) + 5)).strftime("%Y-%m-%d")
        end = self.today_open_utc().strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            raw = self.b.bars(need, "5Min", start, end)
        except AlpacaError as e:
            self.log("error", f"Time Machine couldn't load history: {e}")
            return
        for s in need:
            sess = timemachine.sessions_from(raw.get(s, []))
            keep = sorted(sess)[-config.TM_LOOKBACK_DAYS:]
            sess = {d: sess[d] for d in keep}
            self.hist[s] = {"sessions": sess, "results": timemachine.history(sess)}
        self.pooled_results = [r for h in self.hist.values() for r in h["results"]]

    def risk_budget_left(self):
        """Today's loss limit minus losses already taken minus what open day trades could still lose."""
        start = self.s["day"].get("start_equity") or self.equity()
        today = self.now.strftime("%Y-%m-%d")
        realized = sum(t["pnl"] for t in self.s["trades"] if t["kind"] == "day" and t["exit_time"].startswith(today))
        at_risk = sum(max(0.0, (self.price(p["sym"]) - p["stop"]) * p["qty"])
                      for p in self.s["open"].values() if p["kind"] == "day" and p.get("stop"))
        return start * config.DAILY_LOSS_LIMIT + min(0.0, realized) - at_risk

    def correlation(self, a, b):
        """How closely two stocks' daily moves matched over the Time Machine's history (-1 to 1)."""
        sa, sb = self.hist.get(a, {}).get("sessions", {}), self.hist.get(b, {}).get("sessions", {})
        days = sorted(set(sa) & set(sb))
        if len(days) < 15:
            return 0.0
        ra = [sa[d][-1]["c"] / sa[d][0]["o"] - 1 for d in days]
        rb = [sb[d][-1]["c"] / sb[d][0]["o"] - 1 for d in days]
        ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
        cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
        va, vb = sum((x - ma) ** 2 for x in ra), sum((y - mb) ** 2 for y in rb)
        return cov / (va * vb) ** 0.5 if va and vb else 0.0

    def hist_stats(self, sym, setup="orb"):
        return timemachine.summarize(self.hist.get(sym, {}).get("results", []), setup)

    def check_daily_loss(self):
        day = self.s["day"]
        if day["halted"]:
            return
        start = day["start_equity"]
        today = self.now.strftime("%Y-%m-%d")
        # only day trades count here; an overnight move in a long hold shouldn't stop day trading
        day_pnl = sum(t["pnl"] for t in self.s["trades"] if t["kind"] == "day" and t["exit_time"].startswith(today))
        day_pnl += sum((self.price(p["sym"]) - p["entry"]) * p["qty"] for p in self.s["open"].values() if p["kind"] == "day")
        if start and day_pnl / start <= -config.DAILY_LOSS_LIMIT:
            day["halted"] = True
            self.log("think", f"Down {config.DAILY_LOSS_LIMIT:.0%} today. Closing day trades and stopping until tomorrow.")
            for key in [k for k, p in self.s["open"].items() if p["kind"] == "day"]:
                self.close_trade(key, "Daily loss limit: done for the day.")

    def swing_review(self):
        """Once a day near the close: decide on longer holds using 3-month momentum + 100-day trend."""
        day = self.s["day"]
        day["swing_done"] = True
        start = (self.now - timedelta(days=220)).strftime("%Y-%m-%d")
        try:
            daily = self.b.bars(config.SWING_WATCHLIST, "1Day", start)
        except AlpacaError as e:
            self.log("error", f"Long-hold review failed: {e}")
            return
        ranked = []
        for s, bs in daily.items():
            c = [b["c"] for b in bs]
            if len(c) < config.TREND_DAYS + 1:
                continue
            mom = c[-1] / c[-1 - config.MOMENTUM_DAYS] - 1
            sma = sum(c[-config.TREND_DAYS:]) / config.TREND_DAYS
            if c[-1] > sma and mom > 0:
                ranked.append((mom, s, sma, c[-1]))
        ranked.sort(reverse=True)
        held = [p["sym"] for p in self.s["open"].values() if p["kind"] == "swing"]
        top_syms = [s for _, s, _, _ in ranked[:config.SWING_HOLDINGS * 2]]
        for s in held:
            if s not in top_syms:
                self.close_trade(f"swing:{s}", "Lost its uptrend or fell out of my top picks. Moving on.")
        held = [p["sym"] for p in self.s["open"].values() if p["kind"] == "swing"]
        keep = [r for r in ranked if r[1] in held][:config.SWING_HOLDINGS]
        for r in ranked:
            if len(keep) >= config.SWING_HOLDINGS:
                break
            if r not in keep:
                keep.append(r)
        budget = self.equity() * config.SWING_MAX * self.caution()
        cool = self.s.get("cooldown", {})
        for mom, s, sma, last in keep:
            if s in held:
                continue
            if cool.get(s, "") > self.now.strftime("%Y-%m-%d"):
                self.log("think", f"Skipping {s} as a long hold: it hit its stop loss recently. Waiting until {cool[s]}.")
                continue
            dollars = min(budget / config.SWING_HOLDINGS, self.s["cash"] - self.equity() * config.CASH_RESERVE)
            why = (f"Up {mom:.1%} over 3 months and above its 100-day average (${sma:.2f}): a steady uptrend "
                   f"worth holding. Stop loss {config.SWING_STOP:.0%} below entry.")
            self.open_trade("swing", s, dollars, last, why)
        if not ranked:
            self.log("think", "No ETF is in a clean uptrend. No long holds today.")

    # ---------------------------------------------------------------- loop
    def add_curve(self, force=False):
        if force or time.time() - self.last_curve > 900:
            self.last_curve = time.time()
            self.s["curve"].append([self.now.strftime("%Y-%m-%d %H:%M"), round(self.equity(), 2)])
            self.s["curve"] = self.s["curve"][-3000:]

    def die(self):
        self.log("death", f"Down to {self.health():.0%} of starting money. Selling everything.")
        for key in list(self.s["open"]):
            self.close_trade(key, "Hit the max-loss limit: sold everything.")
        self.s["alive"] = False
        self.s["died"] = self.now.strftime("%Y-%m-%d %H:%M")
        self.log("death", f"Stopped trading for good with ${self.equity():,.2f} after {len(self.s['trades'])} trades.")

    def step(self):
        self.now = datetime.now(ET)
        minute = mins_since_open(self.now)
        self.start_day()
        day = self.s["day"]
        if config.SCAN_MOVERS and minute >= 5 and time.time() - self.last_scan > config.SCAN_EVERY_MIN * 60:
            self.last_scan = time.time()
            self.scan_market()
        open_syms = sorted({p["sym"] for p in self.s["open"].values()})
        watch = sorted(set(day["watch"]) | {p["sym"] for p in self.s["open"].values() if p["kind"] == "day"})
        if time.time() - self.last_news > config.NEWS_EVERY_MIN * 60:
            self.last_news = time.time()
            try:
                self.news.refresh(sorted(set(watch) | set(open_syms)), self.log)
            except Exception as e:
                self.log("error", f"News check failed: {e}")
        self.load_avg_volume(watch)
        self.load_history(watch)
        self.update_minute_bars(watch)
        self.s["prices"].update(self.b.latest_prices(sorted(set(watch) | set(open_syms))))

        if self.health() <= self.s["death_line"]:
            self.die()
            return
        self.check_daily_loss()
        self.manage_positions(minute)
        self.look_for_day_trades(minute)
        if config.SWING_ENABLED and not day["swing_done"] and minute >= self.flatten_min() + 2:
            self.swing_review()
        self.s["peak"] = round(max(self.s.get("peak", self.s["lifeline"]), self.equity()), 2)
        self.s["days"][day["date"]]["end"] = round(self.equity(), 2)
        self.add_curve()


def _git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True)


def git_sync(state=None):
    """Saves memory + dashboard to GitHub. If someone else changed the repo meanwhile, the bot's own
    files always win, and a stuck save can never block later saves."""
    try:
        if os.path.isdir(".git/rebase-merge") or os.path.isdir(".git/rebase-apply"):
            _git("rebase", "--abort")
        _git("add", config.STATE_FILE, config.DASHBOARD_FILE)
        if _git("diff", "--cached", "--quiet").returncode:
            _git("commit", "-qm", "Lifeline update")
        for _ in range(3):
            if _git("push", "-q").returncode == 0:
                return
            if _git("pull", "-q", "--rebase", "-X", "theirs").returncode != 0:
                # fall back: take the latest code from GitHub, then re-write our own files on top
                _git("rebase", "--abort")
                _git("fetch", "-q", "origin")
                br = _git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
                _git("reset", "-q", "--hard", "origin/" + (br if br not in ("", "HEAD") else "main"))
                if state is not None:
                    save_state(state)
                    dashboard.write(state, config.DASHBOARD_FILE)
                _git("add", config.STATE_FILE, config.DASHBOARD_FILE)
                _git("commit", "-qm", "Lifeline update")
        print("git sync: couldn't push after 3 tries; will try again later", flush=True)
    except Exception as e:
        print("git sync failed:", e, flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true", help="print status and rebuild the dashboard")
    ap.add_argument("--max-minutes", type=float, default=1e9, help="stop after this many minutes")
    ap.add_argument("--wait-minutes", type=float, default=120, help="how long to wait for the market to open")
    args = ap.parse_args()
    os.makedirs(os.path.dirname(config.DASHBOARD_FILE), exist_ok=True)
    state = load_state()

    if args.status:
        dashboard.write(state, config.DASHBOARD_FILE)
        eq = state["cash"] + sum(p["qty"] * state["prices"].get(p["sym"], p["entry"]) for p in state["open"].values())
        print(f"{'ALIVE' if state['alive'] else 'DEAD'} · ${eq:,.2f} · health {eq / state['lifeline']:.0%} · "
              f"{len(state['trades'])} trades · dashboard: {config.DASHBOARD_FILE}")
        return
    if not state["alive"]:
        print(f"Lifeline died on {state['died']}. Delete {config.STATE_FILE} to start a new life.")
        dashboard.write(state, config.DASHBOARD_FILE)
        return

    b = Alpaca()
    acct = b.account()
    if float(acct["equity"]) < 25_000:
        sys.exit("Your paper account needs at least $25,000 (pattern day trader rule). "
                 "Reset it in Alpaca to $100,000; the bot only uses its own LIFELINE slice.")
    if state["born"] is None and float(acct["cash"]) < config.LIFELINE:
        sys.exit("Not enough cash in the paper account for the LIFELINE.")

    t0 = time.time()
    modes.apply(state.get("mode", "normal"))
    trader = Trader(state, b)
    modes.check_commands(state, trader.log)
    last_mode_check = time.time()
    cleaned = False
    sync = bool(os.environ.get("LIFELINE_GIT_SYNC"))
    while True:
        clock = b.clock()
        if not clock["is_open"]:
            wait = (parse_t(clock["next_open"]) - parse_t(clock["timestamp"])).total_seconds()
            if state["day"].get("date") == datetime.now(ET).strftime("%Y-%m-%d") or wait > args.wait_minutes * 60:
                print(f"Market closed. Next open: {clock['next_open']}")
                break
            print(f"Market opens in {wait / 60:.0f} min. Waiting...", flush=True)
            if wait < 90 * 60 and not trader.hist:
                # do the homework before the bell: study each stock's history so it's ready at 9:30
                try:
                    trader.now = datetime.now(ET)
                    trader.load_avg_volume(config.DAY_WATCHLIST)
                    trader.load_history(config.DAY_WATCHLIST)
                    print(f"Studied {len(trader.hist)} stocks before the open.", flush=True)
                except Exception as e:
                    print(f"Pre-open study failed (will retry at the open): {e}", flush=True)
            time.sleep(min(wait + 5, 300))
            continue
        trader.close_min = mins_since_open(parse_t(clock["next_close"]).astimezone(ET))
        # one-time housekeeping: sell leftovers that aren't part of the bot's records (not counted as trades)
        for sym, qty in list(state.get("cleanup", {}).items()):
            try:
                if b.market_order(sym, "sell", qty):
                    print(f"Housekeeping: sold leftover {qty:g} {sym}.", flush=True)
                    del state["cleanup"][sym]
            except AlpacaError as e:
                print(f"Housekeeping sell of {sym} failed: {e}", flush=True)
        if time.time() - last_mode_check > 50:
            last_mode_check = time.time()
            modes.check_commands(state, trader.log)
        try:
            trader.step()
        except AlpacaError as e:
            trader.log("error", f"Alpaca problem: {e}. Trying again next minute.")
        save_state(state)
        dashboard.write(state, config.DASHBOARD_FILE)
        if sync and time.time() - trader.last_sync > 900:
            trader.last_sync = time.time()
            git_sync(state)
        live.publish(state)
        if not state["alive"]:
            break
        if (time.time() - t0) / 60 > args.max_minutes:
            # out of time for this run while the market is still open: ask for the next shift
            open(".handoff", "w").write("1")
            print("Run time is up; handing off to a fresh run.", flush=True)
            break
        # Between trading checks, keep the live dashboard fresh every few seconds.
        next_step = time.time() + config.CHECK_EVERY_SEC
        while time.time() < next_step:
            time.sleep(config.LIVE_EVERY_SEC if live.enabled() else max(1, next_step - time.time()))
            if live.enabled():
                syms = sorted({p["sym"] for p in state["open"].values()})
                if syms:
                    try:
                        state["prices"].update(b.latest_prices(syms))
                    except AlpacaError:
                        pass
                live.publish(state)

    save_state(state)
    dashboard.write(state, config.DASHBOARD_FILE)
    live.publish(state, mode="sleep" if state["alive"] else "stopped")
    if sync:
        git_sync(state)


if __name__ == "__main__":
    main()
