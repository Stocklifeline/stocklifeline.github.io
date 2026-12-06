"""Reads live headlines and decides whether they're good or bad for each stock.

With ANTHROPIC_API_KEY set, Claude rates each headline (-2 very bad ... +2 very good).
Without it, a simple keyword check is used.
"""
import json
import re
import urllib.request
from datetime import datetime, timedelta, timezone

import config

GOOD = ["beats", "beat estimates", "raises guidance", "raised guidance", "upgrade", "upgraded", "record revenue",
        "buyback", "approval", "approved", "partnership", "surges", "soars", "jumps", "outperform", "strong demand",
        "contract", "acquire", "wins"]
BAD = ["misses", "missed", "cuts guidance", "lowers guidance", "downgrade", "downgraded", "lawsuit", "probe",
       "investigation", "recall", "plunges", "tumbles", "sinks", "fraud", "sec charges", "layoffs", "halts",
       "delay", "underperform", "bankruptcy", "offering", "dilution", "warning"]


def keyword_score(text):
    t = text.lower()
    s = sum(1 for w in GOOD if w in t) - sum(1 for w in BAD if w in t)
    return max(-2, min(2, s)), "keyword check"


def claude_scores(articles):
    """One Claude call rates a batch of new headlines. Returns {id: (score, reason)}."""
    items = [{"id": a["id"], "symbols": a.get("symbols", [])[:5], "headline": a["headline"],
              "summary": re.sub(r"<[^>]+>", "", a.get("summary") or "")[:300]} for a in articles]
    prompt = ("You are a disciplined stock trader's news analyst. For each article, rate how it should move "
              "the stock(s) TODAY: -2 very bad, -1 bad, 0 neutral/noise/old news, 1 good, 2 very good. "
              "Most headlines are 0. Be skeptical of hype. Reply with ONLY a JSON array like "
              '[{"id":123,"score":0,"reason":"<10 words"}].\n\n' + json.dumps(items))
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", method="POST",
        data=json.dumps({"model": config.NEWS_MODEL, "max_tokens": 2000,
                         "messages": [{"role": "user", "content": prompt}]}).encode(),
        headers={"x-api-key": config.ANTHROPIC_API_KEY, "anthropic-version": "2023-06-01",
                 "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        text = json.loads(r.read())["content"][0]["text"]
    arr = json.loads(text[text.index("["): text.rindex("]") + 1])
    return {int(x["id"]): (max(-2, min(2, int(x["score"]))), str(x.get("reason", ""))[:80]) for x in arr}


class NewsDesk:
    def __init__(self, broker, state):
        self.b = broker
        self.cache = state.setdefault("news_cache", {})  # article id -> article info + score

    def refresh(self, symbols, log):
        start = (datetime.now(timezone.utc) - timedelta(hours=18)).strftime("%Y-%m-%dT%H:%M:%SZ")
        fresh = []
        for i in range(0, len(symbols), 20):
            for a in self.b.news(symbols[i:i + 20], start):
                if str(a["id"]) not in self.cache:
                    fresh.append(a)
        if not fresh:
            return
        scores = {}
        if config.ANTHROPIC_API_KEY:
            try:
                scores = claude_scores(fresh)
            except Exception as e:
                log("think", f"Couldn't reach Claude for news ({e}); using keyword check.")
        for a in fresh:
            sc, why = scores.get(a["id"]) or keyword_score(a["headline"] + " " + (a.get("summary") or ""))
            self.cache[str(a["id"])] = {"t": a["created_at"], "symbols": a.get("symbols", []),
                                       "headline": a["headline"], "url": a.get("url", ""),
                                       "score": sc, "why": why}
            if abs(sc) >= 2:
                tag = "very good" if sc > 0 else "very bad"
                log("news", f"{'/'.join(a.get('symbols', [])[:3])}: {tag} news — {a['headline']} ({why})")
        # keep the cache small: drop anything older than 2 days
        cutoff = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        for k in [k for k, v in self.cache.items() if v["t"] < cutoff]:
            del self.cache[k]

    def for_symbol(self, sym, hours=18):
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
        arts = [v for v in self.cache.values() if sym in v["symbols"] and v["t"] >= cutoff]
        arts.sort(key=lambda v: v["t"], reverse=True)
        score = max(-3, min(3, sum(a["score"] for a in arts)))
        return score, arts[:5]
