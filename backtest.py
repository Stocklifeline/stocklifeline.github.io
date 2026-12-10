"""
Backtest: replays Lifeline's day-trading strategy over past real market days.

    python backtest.py              last 60 trading days
    python backtest.py --days 120

Uses real 5-minute candles from Alpaca, the same entry rule, stops, targets, position sizing,
daily loss limit and Time Machine check as the live bot (the Time Machine only sees days
BEFORE each test day, so it can't cheat). News and the mover scanner can't be replayed,
so this tests the core strategy on the main watchlist. Writes docs/backtest.html.
"""
import argparse
from datetime import datetime, timedelta

import config
import dashboard
import timemachine as tm
from broker import Alpaca

SLIP = 0.0005   # 0.05% worse price on every buy and sell, to be realistic


def run(days):
    b = Alpaca()
    syms = sorted(set(config.DAY_WATCHLIST) | {"SPY"})
    need = days + config.TM_LOOKBACK_DAYS + 25
    start = (datetime.now() - timedelta(days=int(need * 1.5) + 10)).strftime("%Y-%m-%d")
    print(f"Downloading 5-minute candles for {len(syms)} stocks since {start}...", flush=True)
    raw = b.bars(syms, "5Min", start)
    S = {s: tm.sessions_from(raw.get(s, [])) for s in syms}
    all_days = sorted(set().union(*[set(v) for v in S.values()]))
    test_days = all_days[-days:]

    lifeline = float(config.LIFELINE)
    st = {"alive": True, "born": test_days[0] if test_days else None, "died": None, "cash": lifeline,
          "open": {}, "trades": [], "curve": [], "days": {}, "day": {}, "log": [], "prices": {},
          "lifeline": lifeline, "death_line": config.DEATH_LINE, "title": "Lifeline backtest"}
    eq = lifeline
    peak = lifeline
    log = lambda d, k, t: st["log"].append({"t": d + " 16:00", "kind": k, "text": t})

    for d in test_days:
        if not st["alive"]:
            break
        di = all_days.index(d)
        past = all_days[max(0, di - config.TM_LOOKBACK_DAYS):di]
        # Time Machine stats from days before this one only
        results = {s: tm.history({x: S[s][x] for x in past if x in S[s]}) for s in syms}
        pooled_all = [r for v in results.values() for r in v]
        avgvol = {}
        for s in syms:
            prev = [x for x in all_days[max(0, di - 20):di] if x in S[s]]
            avgvol[s] = sum(sum(bb["v"] for bb in S[s][x]) for x in prev) / len(prev) if prev else 0
        day_start, traded, opened, halted, ntr = eq, set(), {}, False, 0
        st["days"][d] = {"start": round(eq, 2), "end": None, "pnl": 0.0}
        peak = max(peak, eq)
        dd_factor = max(0.5, 1 - 0.5 * (1 - eq / peak) / config.DRAWDOWN_HALF_AT)
        caution = max(0.0, min(1.0, (eq / lifeline - config.DEATH_LINE) / (1 - config.DEATH_LINE), dd_factor))
        def close(s, k, exit_px, how):
            nonlocal eq
            p, bars = opened[s], S[s][d]
            bar = bars[k]
            px = exit_px * (1 - SLIP)
            pnl = (px - p["entry"]) * p["qty"]
            eq += pnl
            risk = (p["entry"] - p["init_stop"]) * p["qty"]
            st["trades"].append({
                "id": len(st["trades"]) + 1, "kind": "day", "sym": s, "qty": round(p["qty"], 4),
                "entry": round(p["entry"], 4), "exit": round(px, 4),
                "entry_time": f"{d} {bars[p['i']]['t'].strftime('%H:%M')}", "exit_time": f"{d} {bar['t'].strftime('%H:%M')}",
                "pnl": round(pnl, 2), "pnl_pct": round((px / p["entry"] - 1) * 100, 2), "r": round(pnl / risk, 2),
                "why_in": p["why"], "why_out": how, "news": [], "levels": p["levels"], "stop": p["init_stop"],
                "target": p["target"], "odds": p["odds"],
                "chart": {"unit": "min", "pts": [[x["t"].strftime("%H:%M"), x["c"]] for x in bars]}})
            st["days"][d]["pnl"] = round(st["days"][d]["pnl"] + pnl, 2)
            st["curve"].append([f"{d} {bar['t'].strftime('%H:%M')}", round(eq, 2)])
            del opened[s]
        nbars = max((len(S[s].get(d, [])) for s in syms), default=0)
        for k in range(nbars):
            # ---- manage open trades on this candle
            for s in list(opened):
                p, bars = opened[s], S[s][d]
                if k >= len(bars) or k <= p["i"]:
                    continue
                bar, exit_px, how = bars[k], None, None
                if bar["l"] <= p["stop"]:
                    exit_px, how = p["stop"], ("Fell back to breakeven." if p["be"] else "Hit stop loss.")
                elif bar["h"] >= p["target"]:
                    exit_px, how = p["target"], f"Hit target: took the {config.REWARD_RISK:g}x profit."
                elif tm.minute_of(bar["t"]) >= tm.minute_of_hm(config.FLATTEN_AT) - 5 or k == len(bars) - 1:
                    exit_px, how = bar["c"], "End of day: closed before the bell."
                if exit_px is None:
                    if not p["be"] and bar["h"] >= p["entry"] + (p["entry"] - p["init_stop"]):
                        p["stop"], p["be"] = max(p["stop"], p["entry"]), True
                    continue
                close(s, k, exit_px, how)
            if not halted and eq / day_start - 1 <= -config.DAILY_LOSS_LIMIT:
                halted = True
            if eq / lifeline <= config.DEATH_LINE:
                st["alive"], st["died"] = False, d
                log(d, "death", f"Lost half its money. Stopped for good with ${eq:,.2f}.")
                break
            # ---- look for entries on this candle's close
            if halted or len(opened) >= config.MAX_OPEN_DAY or ntr >= config.MAX_DAY_TRADES:
                continue
            spy = S["SPY"].get(d, [])[:k + 1]
            if config.MARKET_FILTER and len(spy) == k + 1 and spy[-1]["c"] < tm.vwap(spy) * (1 - config.MARKET_FILTER_MARGIN):
                continue
            cands = []
            for s in config.DAY_WATCHLIST:
                bars = S[s].get(d, [])
                if s in opened or k >= len(bars):
                    continue
                sig = next((x for x in tm.signals(bars, k) if f"{s}/{x['setup']}" not in traded
                            and (x["target"] - x["entry"]) / x["entry"] >= config.MIN_TARGET_PCT), None)
                if not sig:
                    continue
                elapsed = max(0.05, (tm.minute_of(bars[k]["t"]) + 5) / 390)
                rvol = sum(x["v"] for x in bars[:k + 1]) / (avgvol[s] * elapsed) if avgvol[s] else 0
                if rvol < config.MIN_RVOL:
                    continue
                traded.add(f"{s}/{sig['setup']}")
                ok, stt, scope, text = tm.verdict(tm.summarize(results[s], sig["setup"]),
                                                  tm.summarize(pooled_all, sig["setup"]), sig["name"])
                if not ok:
                    continue
                cands.append((rvol + stt["avg_r"], s, sig, rvol, {"history": stt, "scope": scope, "text": text, "sim": None}))
            cands.sort(key=lambda x: x[0], reverse=True)
            for _, s, sig, rvol, odds in cands[:config.MAX_OPEN_DAY - len(opened)]:
                entry = sig["entry"] * (1 + SLIP)
                per = entry - sig["stop"]
                if per <= 0:
                    continue
                used = sum(p["qty"] * p["entry"] for p in opened.values())
                at_risk = sum(max(0.0, (p["entry"] - p["stop"]) * p["qty"]) for p in opened.values())
                budget = day_start * config.DAILY_LOSS_LIMIT + min(0.0, eq - day_start) - at_risk
                risk = eq * config.RISK_PER_TRADE * caution
                if budget < risk * 0.5:
                    break
                risk = min(risk, budget)
                dollars = min(risk / per * entry, eq * config.MAX_POSITION, eq * (1 - config.CASH_RESERVE) - used)
                if dollars < 5:
                    continue
                opened[s] = {"i": k, "qty": dollars / entry, "entry": entry, "stop": sig["stop"], "init_stop": sig["stop"],
                             "target": entry + per * config.REWARD_RISK, "be": False, "odds": odds,
                             "levels": {"or_high": sig["or_high"], "or_low": sig["or_low"], "vwap": round(sig["vwap"], 4)},
                             "why": (f"{sig['desc']} on {rvol:.1f}x normal volume, above VWAP ${sig['vwap']:.2f}. {odds['text']}")}
                ntr += 1
        for s in list(opened):   # anything still open (missing candles) closes at its last candle
            close(s, len(S[s][d]) - 1, S[s][d][-1]["c"], "End of day: closed before the bell.")
        st["days"][d]["end"] = round(eq, 2)
        st["curve"].append([f"{d} 16:00", round(eq, 2)])

    st["cash"] = eq
    t = st["trades"]
    wins = sum(1 for x in t if x["pnl"] > 0)
    spy_days = [x for x in test_days if x in S["SPY"]]
    spy_ret = (S["SPY"][spy_days[-1]][-1]["c"] / S["SPY"][spy_days[0]][0]["o"] - 1) * 100 if spy_days else 0
    summary = (f"{len(test_days)} trading days ({test_days[0]} to {test_days[-1]}): {len(t)} trades, "
               f"{(wins / len(t) * 100 if t else 0):.0f}% winners, ${lifeline:,.0f} → ${eq:,.2f} "
               f"({(eq / lifeline - 1) * 100:+.2f}%). Just holding SPY: {spy_ret:+.2f}%.")
    st["note"] = summary
    log(test_days[-1], "status", summary)
    dashboard.write(st, "docs/backtest.html")
    print(summary + "\nPage: docs/backtest.html")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--rogue", action="store_true", help="test rogue-mode settings")
    args = ap.parse_args()
    if args.rogue:
        import modes
        modes.apply("rogue")
    run(args.days)
