"""
Live feed: pushes a small snapshot to a free Firebase Realtime Database every few seconds,
so the dashboard updates instantly instead of waiting for GitHub Pages to rebuild.

Optional. Set FIREBASE_URL (e.g. https://stocklifeline-default-rtdb.firebaseio.com) and
FIREBASE_SECRET (the database secret) to turn it on. Without them, nothing happens.
"""
import json
import time
import urllib.request

import config

_last_error = 0.0


def enabled():
    return bool(config.FIREBASE_URL and config.FIREBASE_SECRET)


def snapshot(state, mode="work"):
    eq = state["cash"] + sum(p["qty"] * state["prices"].get(p["sym"], p["entry"]) for p in state["open"].values())
    day = state.get("day", {})
    start = (state.get("days", {}).get(day.get("date"), {}) or {}).get("start")
    opens = []
    for p in state["open"].values():
        px = state["prices"].get(p["sym"], p["entry"])
        opens.append({k: p.get(k) for k in ("kind", "sym", "qty", "entry", "entry_time", "stop", "target", "why")}
                     | {"price": round(px, 4), "upnl": round((px - p["entry"]) * p["qty"], 2)})
    recent = [{k: v for k, v in t.items() if k != "chart"} for t in state["trades"][-10:]]
    return {"t": int(time.time()), "mode": mode, "alive": state["alive"], "equity": round(eq, 2),
            "today": round(eq - start, 2) if start else 0.0, "today_date": day.get("date"),
            "open": opens, "log": state["log"][-12:], "trades_n": len(state["trades"]),
            "recent": recent, "watch": day.get("watch", []), "mode": state.get("mode", "normal")}


def publish(state, mode="work"):
    """Sends the snapshot. Never crashes the bot if Firebase is down."""
    global _last_error
    if not enabled():
        return
    try:
        url = f"{config.FIREBASE_URL.rstrip('/')}/live.json?auth={config.FIREBASE_SECRET}"
        req = urllib.request.Request(url, data=json.dumps(snapshot(state, mode)).encode(), method="PUT",
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=10).read()
    except Exception as e:
        if time.time() - _last_error > 600:   # don't spam the log
            _last_error = time.time()
            print(f"Live feed failed: {e}", flush=True)
