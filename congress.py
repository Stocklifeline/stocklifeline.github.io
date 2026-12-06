"""
Congress tracker: reads the stock trades House members must disclose (STOCK Act).

The House Clerk posts each Periodic Transaction Report (PTR) as a PDF and lists every
filing in one index per year. This reads the index, downloads new PTRs, and turns them
into rows: member, stock, buy/sell, amount range, trade date, filing date.

Honest limit: members have up to 45 days to report, so these trades are days or weeks old
by the time anyone sees them. Lifeline uses them only as ideas to WATCH, never as a reason
to buy on their own. Needs `pdftotext` (poppler-utils) to read the PDFs.
"""
import io
import re
import shutil
import subprocess
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timedelta

BASE = "https://disclosures-clerk.house.gov/public_disc"
UA = {"User-Agent": "Mozilla/5.0 (Lifeline paper-trading research bot)"}

LINE = re.compile(r"\s(P|S \(partial\)|S|E)\s+(\d{2}/\d{2}/\d{4})\s+(\d{2}/\d{2}/\d{4})\s*(.*)$")
TICKER = re.compile(r"\(([A-Z][A-Z.]{0,6})\)\s*\[(ST|OP)\]")
MONEY = re.compile(r"(Over \$[\d,]+|\$[\d,]+\s*-\s*\$[\d,]+|\$[\d,]+(?:\.\d\d)?\s*-?)")
OWNERS = {"SP": "spouse", "JT": "joint", "DC": "child", "SELF": "self"}


def _get(url, timeout=60):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def list_filings(year):
    """All PTR filings in the year's index: [{doc, member, state, filed}]."""
    z = zipfile.ZipFile(io.BytesIO(_get(f"{BASE}/financial-pdfs/{year}FD.zip")))
    xml = z.read(next(n for n in z.namelist() if n.lower().endswith(".xml")))
    out = []
    for m in ET.fromstring(xml.decode("utf-8-sig", "replace")).iter("Member"):
        if (m.findtext("FilingType") or "").strip() != "P":
            continue
        name = " ".join(x for x in [m.findtext("First"), m.findtext("Last")] if x).strip()
        try:
            filed = datetime.strptime(m.findtext("FilingDate").strip(), "%m/%d/%Y").strftime("%Y-%m-%d")
        except Exception:
            continue
        out.append({"doc": m.findtext("DocID").strip(), "member": name, "state": (m.findtext("StateDst") or "").strip(),
                    "filed": filed, "year": year})
    return out


def parse_ptr(text):
    """Turns a PTR's text (pdftotext -layout) into transaction rows."""
    lines = text.splitlines()
    member = ""
    for ln in lines:
        m = re.match(r"\s*Name:\s+(.*)", ln)
        if m:
            member = m.group(1).replace("Hon. ", "").strip()
            break
    rows = []
    for i, ln in enumerate(lines):
        m = LINE.search(ln)
        if not m:
            continue
        kind, tdate, ndate, rest = m.groups()
        near = " ".join(lines[i:i + 3])
        tk = TICKER.search(near)
        if not tk:
            continue
        amt = MONEY.search(rest)
        amount = amt.group(1).strip() if amt else ""
        if amount.endswith("-"):   # amount wrapped onto the next line
            nxt = re.search(r"(\$[\d,]+)\s*$", lines[i + 1]) if i + 1 < len(lines) else None
            amount = amount + " " + nxt.group(1) if nxt else amount
        owner_tok = ln.strip().split()[0] if ln.strip() else ""
        rows.append({"member": member, "ticker": tk.group(1), "asset": "option" if tk.group(2) == "OP" else "stock",
                     "type": "buy" if kind == "P" else "exchange" if kind == "E" else "sell",
                     "partial": "partial" in kind, "trade_date": _iso(tdate), "notified": _iso(ndate),
                     "amount": re.sub(r"\s+", " ", amount), "owner": OWNERS.get(owner_tok, "")})
    return rows


def _iso(d):
    return datetime.strptime(d, "%m/%d/%Y").strftime("%Y-%m-%d")


def read_pdf(year, doc):
    if not shutil.which("pdftotext"):
        raise RuntimeError("pdftotext not installed")
    pdf = _get(f"{BASE}/ptr-pdfs/{year}/{doc}.pdf")
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(pdf)
        f.flush()
        return subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True, text=True, timeout=60).stdout


def refresh(state, log, days_back=10, max_new=25):
    """Checks for new filings and stores parsed trades in state['congress']."""
    c = state.setdefault("congress", {"seen": [], "trades": [], "checked": None})
    today = datetime.now()
    cutoff = (today - timedelta(days=days_back)).strftime("%Y-%m-%d")
    filings = []
    for y in sorted({today.year, (today - timedelta(days=days_back)).year}):
        filings += list_filings(y)
    new = [f for f in filings if f["filed"] >= cutoff and f["doc"] not in c["seen"]]
    new.sort(key=lambda f: f["filed"], reverse=True)
    found = []
    for f in new[:max_new]:
        try:
            rows = parse_ptr(read_pdf(f["year"], f["doc"]))
        except Exception as e:
            log("error", f"Couldn't read {f['member']}'s filing {f['doc']}: {e}")
            continue
        c["seen"].append(f["doc"])
        for r in rows:
            r.update({"filed": f["filed"], "doc": f["doc"], "state": f["state"],
                      "url": f"{BASE}/ptr-pdfs/{f['year']}/{f['doc']}.pdf"})
            if not r["member"]:
                r["member"] = f["member"]
        found += rows
    if found:
        buys = [r for r in found if r["type"] == "buy"]
        log("congress", f"{len(found)} new Congress trades disclosed ({len(buys)} buys). "
                        + ", ".join(f"{r['member'].split()[-1]} {r['type']} {r['ticker']}" for r in found[:6]))
    c["trades"] = (found + c["trades"])[:300]
    c["seen"] = c["seen"][-2000:]
    c["checked"] = today.strftime("%Y-%m-%d %H:%M")
    return found


def recent_buys(state, days):
    """Stocks members bought (by filing date) in the last `days` days, most-bought first."""
    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    tally = {}
    for r in state.get("congress", {}).get("trades", []):
        if r["type"] == "buy" and r["asset"] == "stock" and r["filed"] >= cutoff:
            t = tally.setdefault(r["ticker"], {"n": 0, "members": set()})
            t["n"] += 1
            t["members"].add(r["member"])
    return sorted(((k, v["n"], sorted(v["members"])) for k, v in tally.items()), key=lambda x: -x[1])
