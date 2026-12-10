"""
The Time Machine: checks the odds before risking money.

1. History: replays the exact entry rule on this stock's last ~60 real sessions and
   counts how often it hit the target vs. the stop.
2. Simulation: replays the rest of today 2,000 times, building each 5-minute candle
   from this stock's own candles at the same time of day in past sessions.
3. Backtest: replays the whole day-trading strategy over past days (see backtest.py).

The same entry rule (orb_signal) is used live, in history and in the backtest,
so the odds describe exactly what the bot does.
"""
import math
import random
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import config

ET = ZoneInfo("America/New_York")


def minute_of(t):
    """Minutes since 9:30 ET."""
    return t.hour * 60 + t.minute - 570


def parse_bars(raw):
    out = []
    for b in raw:
        t = datetime.fromisoformat(b["t"].replace("Z", "+00:00")).astimezone(ET)
        out.append({"t": t, "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"], "v": b["v"],
                    "vw": b.get("vw", b["c"])})
    return out


def sessions_from(raw5):
    """Groups 5-minute bars into regular-hours sessions: {date: [bars]}."""
    days = {}
    for b in parse_bars(raw5):
        m = minute_of(b["t"])
        if 0 <= m < 390:
            days.setdefault(b["t"].strftime("%Y-%m-%d"), []).append(b)
    return days


def to_5min(raw1, now):
    """Builds completed 5-minute candles from today's 1-minute bars."""
    buckets = {}
    for b in parse_bars(raw1):
        m = minute_of(b["t"])
        if m < 0 or m >= 390:
            continue
        k = m // 5
        x = buckets.get(k)
        if not x:
            buckets[k] = {"t": b["t"].replace(minute=b["t"].minute - b["t"].minute % 5), "o": b["o"], "h": b["h"],
                          "l": b["l"], "c": b["c"], "v": b["v"], "vwv": b["vw"] * b["v"]}
        else:
            x["h"], x["l"], x["c"] = max(x["h"], b["h"]), min(x["l"], b["l"]), b["c"]
            x["v"] += b["v"]
            x["vwv"] += b["vw"] * b["v"]
    done = (minute_of(now)) // 5   # the bucket in progress is not complete
    out = []
    for k in sorted(buckets):
        if k < done:
            x = buckets[k]
            x["vw"] = x["vwv"] / x["v"] if x["v"] else x["c"]
            out.append(x)
    return out


def vwap(bars):
    v = sum(b["v"] for b in bars)
    return sum(b["vw"] * b["v"] for b in bars) / v if v else bars[-1]["c"]


def orb_signal(b5, i):
    """Opening-range breakout, judged on a completed 5-minute candle.
    Fires on the FIRST candle that closes above the opening-range high (not too far above it),
    while above VWAP. Returns {entry, stop, target, or_high, or_low, vwap} or None."""
    n_or = config.OPENING_RANGE_MIN // 5
    if i < n_or or minute_of(b5[i]["t"]) < config.OPENING_RANGE_MIN:
        return None
    if minute_of(b5[i]["t"]) > minute_of_hm(config.NO_NEW_TRADES_AFTER):
        return None
    rng = [b for b in b5[:i] if minute_of(b["t"]) < config.OPENING_RANGE_MIN]
    if len(rng) < n_or:
        return None
    orh, orl = max(b["h"] for b in rng), min(b["l"] for b in rng)
    c = b5[i]["c"]
    if any(b["c"] > orh for b in b5[len(rng):i]):   # already broke out earlier: not the first
        return None
    vw = vwap(b5[:i + 1])
    if not (orh < c <= orh * 1.01 and c > vw):
        return None
    stop = max((orh + orl) / 2, c * 0.975)
    if (c - stop) / c < 0.002:
        return None
    return {"entry": c, "stop": stop, "target": c + (c - stop) * config.REWARD_RISK,
            "or_high": orh, "or_low": orl, "vwap": vw, "setup": "orb", "name": "opening-range breakout",
            "desc": f"5-minute candle closed above its opening-range high (${orh:.2f})"}


def flag_signal(b5, i):
    """Bull flag: a sharp rise (the pole), a short tight pause that holds most of the gain (the flag),
    then the first 5-minute close above the top of the pause."""
    m = minute_of(b5[i]["t"])
    if m < 30 or m > minute_of_hm(config.NO_NEW_TRADES_AFTER) or i < 10:
        return None
    atr = sum(b["h"] - b["l"] for b in b5[:i]) / i
    if atr <= 0:
        return None
    c = b5[i]["c"]
    for f in (3, 4, 5):
        if i - f - 4 < 0:
            continue
        flag, pole = b5[i - f:i], b5[i - f - 4:i - f]
        p_lo, p_hi = min(b["l"] for b in pole), max(b["h"] for b in pole)
        gain = p_hi - p_lo
        if gain < 3 * atr or pole[-1]["c"] < p_lo + 0.7 * gain:
            continue
        f_hi, f_lo = max(b["h"] for b in flag), min(b["l"] for b in flag)
        if f_hi > p_hi * 1.001 or f_lo < p_hi - 0.5 * gain or (f_hi - f_lo) > 0.6 * gain:
            continue
        if not (c > f_hi and b5[i - 1]["c"] <= f_hi and c <= f_hi * 1.01):
            continue
        vw = vwap(b5[:i + 1])
        if c <= vw:
            continue
        stop = max(f_lo, c * 0.975)
        if (c - stop) / c < 0.002:
            continue
        return {"entry": c, "stop": stop, "target": c + (c - stop) * config.REWARD_RISK,
                "or_high": f_hi, "or_low": f_lo, "vwap": vw, "setup": "flag", "name": "bull flag",
                "desc": f"Bull flag: jumped {gain / p_lo:.1%} in 20 minutes, paused tightly, then a 5-minute candle closed above the pause (${f_hi:.2f})"}
    return None


SETUPS = {"orb": orb_signal, "flag": flag_signal}


def signals(b5, i):
    """Every setup that fires on candle i."""
    out = []
    for fn in SETUPS.values():
        s = fn(b5, i)
        if s:
            out.append(s)
    return out


def minute_of_hm(s):
    h, m = s.split(":")
    return int(h) * 60 + int(m) - 570


def simulate_exit(b5, i, entry, stop, target):
    """Walks forward from candle i. Stop counts first if both are hit in one candle (cautious)."""
    flat = minute_of_hm(config.FLATTEN_AT)
    risk = entry - stop
    for j in range(i + 1, len(b5)):
        b = b5[j]
        if b["l"] <= stop:
            return -1.0, "stop", j, stop
        if b["h"] >= target:
            return (target - entry) / risk, "target", j, target
        if minute_of(b["t"]) >= flat - 5:
            return (b["c"] - entry) / risk, "close", j, b["c"]
    last = b5[-1]["c"]
    return (last - entry) / risk, "close", len(b5) - 1, last


def history(sessions):
    """Every past day each setup fired on this stock (first time per setup per day), and what happened."""
    results = []
    for day in sorted(sessions):
        b5 = sessions[day]
        seen = set()
        for i in range(len(b5)):
            for s in signals(b5, i):
                if s["setup"] in seen:
                    continue
                seen.add(s["setup"])
                r, how, _, _ = simulate_exit(b5, i, s["entry"], s["stop"], s["target"])
                results.append({"day": day, "r": round(r, 3), "how": how, "setup": s["setup"]})
    return results


def summarize(results, setup=None):
    if setup:
        results = [x for x in results if x.get("setup", "orb") == setup]
    n = len(results)
    if not n:
        return {"n": 0, "wins": 0, "stops": 0, "closes": 0, "win_pct": 0.0, "avg_r": 0.0}
    return {"n": n, "wins": sum(1 for x in results if x["how"] == "target"),
            "stops": sum(1 for x in results if x["how"] == "stop"),
            "closes": sum(1 for x in results if x["how"] == "close"),
            "win_pct": round(100 * sum(1 for x in results if x["r"] > 0) / n, 1),
            "avg_r": round(sum(x["r"] for x in results) / n, 3)}


def monte_carlo(sessions, after_minute, entry, stop, target, runs=2000, seed=None):
    """Replays the rest of the day `runs` times from this stock's own past candles at each time of day."""
    slots = {}
    for b5 in sessions.values():
        for b in b5:
            if b["o"] > 0:
                slots.setdefault(minute_of(b["t"]) // 5, []).append(
                    (b["h"] / b["o"], b["l"] / b["o"], b["c"] / b["o"]))
    flat = minute_of_hm(config.FLATTEN_AT)
    start, end = after_minute // 5 + 1, (flat - 5) // 5
    if start > end or not slots:
        return None
    rng = random.Random(seed)
    hit_t = hit_s = 0
    rs = []
    risk = entry - stop
    for _ in range(runs):
        p, outcome = entry, None
        for k in range(start, end + 1):
            pool = slots.get(k)
            if not pool:
                continue
            rh, rl, rc = pool[rng.randrange(len(pool))]
            if p * rl <= stop:
                outcome = -1.0; hit_s += 1; break
            if p * rh >= target:
                outcome = (target - entry) / risk; hit_t += 1; break
            p *= rc
        rs.append(outcome if outcome is not None else (p - entry) / risk)
    return {"runs": runs, "target_pct": round(100 * hit_t / runs, 1), "stop_pct": round(100 * hit_s / runs, 1),
            "open_pct": round(100 * (runs - hit_t - hit_s) / runs, 1), "avg_r": round(sum(rs) / runs, 3)}


def verdict(sym_stats, pooled_stats, name="setup"):
    """Decides whether history supports taking the trade. Returns (ok, stats_used, scope, text)."""
    if sym_stats["n"] >= config.TM_MIN_SAMPLES:
        st, scope = sym_stats, "this stock"
    elif pooled_stats["n"] >= config.TM_MIN_SAMPLES:
        st, scope = pooled_stats, "all watched stocks"
    else:
        return True, sym_stats, "not enough history", "Not enough past signals to judge yet."
    text = (f"Time Machine ({name}), past {config.TM_LOOKBACK_DAYS} days on {scope}: fired {st['n']}x, {st['wins']} hit target, "
            f"{st['stops']} hit stop, avg {st['avg_r']:+.2f}R per trade.")
    return st["avg_r"] >= config.TM_MIN_AVG_R, st, scope, text
