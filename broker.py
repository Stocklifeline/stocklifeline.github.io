"""Alpaca paper trading + market data + news. Standard library only."""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

import config


class AlpacaError(Exception):
    pass


class Alpaca:
    def __init__(self):
        if not config.ALPACA_KEY or not config.ALPACA_SECRET:
            raise SystemExit("Missing ALPACA_KEY / ALPACA_SECRET (your Alpaca *paper* keys). See README.")
        if "paper-api" not in config.TRADING_URL:
            raise SystemExit("Refusing to run: TRADING_URL must be the paper endpoint.")
        self.h = {"APCA-API-KEY-ID": config.ALPACA_KEY, "APCA-API-SECRET-KEY": config.ALPACA_SECRET,
                  "Content-Type": "application/json"}

    def _req(self, method, url, body=None, params=None, tries=3):
        if params:
            url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        data = json.dumps(body).encode() if body is not None else None
        for attempt in range(tries):
            try:
                req = urllib.request.Request(url, data=data, method=method, headers=self.h)
                with urllib.request.urlopen(req, timeout=30) as r:
                    t = r.read().decode()
                    return json.loads(t) if t else None
            except urllib.error.HTTPError as e:
                msg = e.read().decode(errors="replace")
                if e.code in (429, 500, 502, 503, 504) and attempt < tries - 1:
                    time.sleep(2 + attempt * 3)
                    continue
                raise AlpacaError(f"{e.code} {url.split('?')[0]}: {msg}")
            except (urllib.error.URLError, TimeoutError) as e:
                if attempt < tries - 1:
                    time.sleep(3)
                    continue
                raise AlpacaError(str(e))

    # ----- account / clock
    def clock(self):
        return self._req("GET", f"{config.TRADING_URL}/v2/clock")

    def account(self):
        return self._req("GET", f"{config.TRADING_URL}/v2/account")

    # ----- market data (IEX feed = free real-time)
    def bars(self, symbols, timeframe, start, end=None):
        out, token = {s: [] for s in symbols}, None
        while True:
            r = self._req("GET", f"{config.DATA_URL}/v2/stocks/bars", params={
                "symbols": ",".join(symbols), "timeframe": timeframe, "start": start, "end": end,
                "limit": 10000, "feed": "iex", "adjustment": "all", "page_token": token})
            for s, bs in (r.get("bars") or {}).items():
                out.setdefault(s, []).extend(bs)
            token = r.get("next_page_token")
            if not token:
                return out

    def latest_prices(self, symbols):
        r = self._req("GET", f"{config.DATA_URL}/v2/stocks/trades/latest",
                      params={"symbols": ",".join(symbols), "feed": "iex"})
        return {s: t["p"] for s, t in (r.get("trades") or {}).items()}

    def news(self, symbols, start, limit=50):
        r = self._req("GET", f"{config.DATA_URL}/v1beta1/news", params={
            "symbols": ",".join(symbols), "start": start, "limit": limit, "sort": "desc"})
        return r.get("news") or []

    def most_active(self, top=50):
        r = self._req("GET", f"{config.DATA_URL}/v1beta1/screener/stocks/most-actives",
                      params={"by": "volume", "top": top})
        return [x["symbol"] for x in r.get("most_actives", [])]

    def movers(self, top=50):
        r = self._req("GET", f"{config.DATA_URL}/v1beta1/screener/stocks/movers", params={"top": top})
        return [(x["symbol"], x["percent_change"], x["price"]) for x in r.get("gainers", [])]

    def tradable(self, symbol):
        try:
            a = self._req("GET", f"{config.TRADING_URL}/v2/assets/{symbol}")
            name = (a.get("name") or "").lower()
            wild = any(w in name for w in ("2x", "3x", "-2x", "-3x", "ultra", "leveraged", "inverse", " bear ",
                                           " bull ", "daily target", "short "))
            return bool(a.get("tradable") and a.get("fractionable") and a.get("status") == "active" and not wild)
        except AlpacaError:
            return False

    # ----- orders
    def market_order(self, symbol, side, qty):
        """Places a market order and waits for the fill. Returns (filled_qty, avg_price) or None."""
        o = self._req("POST", f"{config.TRADING_URL}/v2/orders", {
            "symbol": symbol, "qty": f"{qty:.4f}".rstrip("0").rstrip("."), "side": side,
            "type": "market", "time_in_force": "day"})
        oid = o["id"]
        for _ in range(30):
            time.sleep(1)
            o = self._req("GET", f"{config.TRADING_URL}/v2/orders/{oid}")
            if o["status"] == "filled":
                return float(o["filled_qty"]), float(o["filled_avg_price"])
            if o["status"] in ("canceled", "rejected", "expired"):
                return None
        try:
            self._req("DELETE", f"{config.TRADING_URL}/v2/orders/{oid}")
            time.sleep(1)
        except AlpacaError:
            pass
        o = self._req("GET", f"{config.TRADING_URL}/v2/orders/{oid}")
        if float(o.get("filled_qty") or 0) > 0:
            return float(o["filled_qty"]), float(o["filled_avg_price"])
        return None
