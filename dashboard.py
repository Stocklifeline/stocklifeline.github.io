"""Builds docs/index.html: one self-contained, tappable dashboard (works on a phone)."""
import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import config


def write(state, path):
    eq = state["cash"] + sum(p["qty"] * state["prices"].get(p["sym"], p["entry"]) for p in state["open"].values())
    opens = []
    for p in state["open"].values():
        px = state["prices"].get(p["sym"], p["entry"])
        opens.append({**p, "price": px, "upnl": round((px - p["entry"]) * p["qty"], 2)})
    data = {
        "alive": state["alive"], "born": state["born"], "died": state["died"],
        "lifeline": state["lifeline"], "death_line": state["death_line"], "equity": round(eq, 2),
        "open": opens, "trades": state["trades"], "curve": state["curve"], "days": state["days"],
        "log": state["log"][-250:], "today": state["day"].get("date"),
        "watch": state["day"].get("watch", []), "scanned": state["day"].get("scanned", {}),
        "swing_stop": config.SWING_STOP,
        "updated": datetime.now(ZoneInfo("America/New_York")).strftime("%b %d, %I:%M %p ET"),
    }
    blob = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    html = TEMPLATE.replace("__DATA__", blob)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta http-equiv="refresh" content="120">
<title>Lifeline</title>
<style>
:root{--bg:#0b0e13;--card:#141922;--line:#252c38;--text:#e8edf4;--mute:#8a94a6;--win:#2fbf71;--loss:#ef4f5a;--warn:#e0a63a;--accent:#7aa7ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;padding:16px 14px 60px;max-width:820px;margin:auto}
h1{font-size:22px;margin:0}.mute{color:var(--mute)}.small{font-size:12.5px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px;margin:12px 0}
.stats{display:grid;grid-template-columns:repeat(2,1fr);gap:12px}@media(min-width:620px){.stats{grid-template-columns:repeat(4,1fr)}}
.stat .v{font-size:22px;font-weight:700}.stat .l{font-size:12px;color:var(--mute)}
.bar{height:14px;background:#1d2430;border-radius:7px;overflow:hidden;margin-top:12px}.fill{height:100%;border-radius:7px}
.win{color:var(--win)}.loss{color:var(--loss)}
.tabs{display:flex;gap:6px;overflow-x:auto;margin:16px 0 8px;scrollbar-width:none}
.tab{padding:7px 13px;border-radius:20px;background:var(--card);border:1px solid var(--line);color:var(--mute);white-space:nowrap;cursor:pointer;font-size:14px}
.tab.on{background:var(--accent);border-color:var(--accent);color:#06101f;font-weight:600}
.row{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:11px 4px;border-bottom:1px solid var(--line);cursor:pointer}
.row:last-child{border-bottom:0}.row:active{background:#1a2030}
.sym{font-weight:700;font-size:16px}.badge{font-size:11px;padding:2px 7px;border-radius:9px;margin-left:6px;vertical-align:2px}
.b-day{background:#1f2f4d;color:#9fc1ff}.b-swing{background:#3a2d12;color:#f2c46b}
.chips{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px}.chip{font-size:12.5px;padding:4px 10px;border-radius:14px;border:1px solid var(--line);cursor:pointer;color:var(--mute)}
.chip.on{color:var(--text);border-color:var(--accent)}
.sbar{height:10px;border-radius:5px;margin-top:5px}
.log li{list-style:none;padding:7px 0;border-bottom:1px solid var(--line);font-size:13.5px}.log ul{padding:0;margin:0}
#modal{position:fixed;inset:0;background:rgba(0,0,0,.6);display:none;align-items:flex-end;justify-content:center;z-index:9}
#modal.on{display:flex}#sheet{background:var(--card);width:100%;max-width:820px;max-height:92vh;overflow-y:auto;border-radius:18px 18px 0 0;padding:18px 16px 40px;border-top:1px solid var(--line)}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:10px 16px;margin:12px 0}.grid div b{display:block;font-size:12px;color:var(--mute);font-weight:500}
.why{background:#0f141c;border-radius:10px;padding:10px 12px;margin:8px 0;font-size:14px}
a{color:var(--accent)}svg text{font-family:inherit}.close{float:right;font-size:26px;line-height:1;cursor:pointer;color:var(--mute);padding:0 4px}
.empty{color:var(--mute);padding:16px 4px;text-align:center}
</style></head><body>
<div id="app"></div>
<div id="modal" onclick="if(event.target.id==='modal')closeM()"><div id="sheet"></div></div>
<script>
const D = __DATA__;
const $ = s => document.querySelector(s);
const money = (v, sign) => (sign ? (v >= 0 ? "+" : "−") : (v < 0 ? "−" : "")) + "$" + Math.abs(v).toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2});
const cls = v => v >= 0 ? "win" : "loss";
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let view = {tab: "trades", kind: "all", res: "all", sym: null, day: null};

const health = D.equity / D.lifeline;
const mood = !D.alive ? "Dead" : health >= 1.1 ? "Thriving" : health >= 1 ? "Healthy" : health >= .85 ? "Hurt" : health >= .7 ? "Wounded" : "Critical";
const hColor = !D.alive ? "#59606d" : health >= 1 ? "var(--win)" : health >= .8 ? "var(--warn)" : "var(--loss)";
const T = D.trades.slice().reverse();
const wins = D.trades.filter(t => t.pnl > 0).length;
const realized = D.trades.reduce((a, t) => a + t.pnl, 0);
const todayPnl = D.today && D.days[D.today] && D.days[D.today].start ? D.equity - D.days[D.today].start : 0;

function lineChart(pts, opts) {
  // pts: [[label, value]], opts: {h, lines:[{v,color,label,dash}], marks:[{i,color,label,onclick}]}
  const W = 760, H = opts.h || 230, pl = 8, pr = 54, pt = 12, pb = 24;
  if (pts.length < 2) return `<div class="empty">Not enough data yet — the chart fills in as it trades.</div>`;
  const vals = pts.map(p => p[1]).concat((opts.lines || []).filter(l => l.v != null && !l.soft).map(l => l.v));
  let lo = Math.min(...vals), hi = Math.max(...vals); const pad = (hi - lo) * .08 || hi * .01; lo -= pad; hi += pad;
  const x = i => pl + i / (pts.length - 1) * (W - pl - pr), y = v => pt + (hi - v) / (hi - lo) * (H - pt - pb);
  let s = `<svg viewBox="0 0 ${W} ${H}" width="100%">`;
  (opts.lines || []).forEach(l => { if (l.v == null || l.v < lo || l.v > hi) return;
    s += `<line x1="${pl}" x2="${W - pr}" y1="${y(l.v)}" y2="${y(l.v)}" stroke="${l.color}" stroke-width="1.3" ${l.dash ? 'stroke-dasharray="5 4"' : ""}/>`
       + `<text x="${W - pr + 4}" y="${y(l.v) + 4}" fill="${l.color}" font-size="11">${esc(l.label)}</text>`; });
  const d = pts.map((p, i) => (i ? "L" : "M") + x(i).toFixed(1) + "," + y(p[1]).toFixed(1)).join("");
  s += `<path d="${d}" fill="none" stroke="${opts.color || "var(--accent)"}" stroke-width="2.2" stroke-linejoin="round"/>`;
  [0, Math.floor((pts.length - 1) / 2), pts.length - 1].forEach(i => s += `<text x="${Math.min(Math.max(x(i), 20), W - pr - 20)}" y="${H - 6}" fill="var(--mute)" font-size="11" text-anchor="middle">${esc(pts[i][0])}</text>`);
  (opts.marks || []).forEach(m => { if (m.i < 0) return; const cx = x(m.i), cy = y(pts[m.i][1]);
    s += `<g ${m.onclick ? `onclick="${m.onclick}" style="cursor:pointer"` : ""}><circle cx="${cx}" cy="${cy}" r="${m.onclick ? 7 : 6}" fill="${m.color}" stroke="#0b0e13" stroke-width="2"/>`
       + (m.label ? `<text x="${cx}" y="${cy - 11}" fill="${m.color}" font-size="11" text-anchor="middle" font-weight="700">${esc(m.label)}</text>` : "") + `</g>`; });
  return s + "</svg>";
}

function header() {
  const bar = Math.max(0, Math.min(1, (health - D.death_line) / (1.5 - D.death_line)));
  return `<h1>${D.alive ? "🫀" : "💀"} Lifeline <span class="mute small">paper trading · real market</span></h1>
  <div class="mute small">Born ${esc(D.born || "—")}${D.died ? " · died " + esc(D.died) : ""} · updated ${esc(D.updated)}</div>
  <div class="card"><div class="stats">
    <div class="stat"><div class="l">Status</div><div class="v" style="color:${hColor}">${mood}</div></div>
    <div class="stat"><div class="l">Health</div><div class="v" style="color:${hColor}">${(health * 100).toFixed(1)}%</div></div>
    <div class="stat"><div class="l">Money</div><div class="v">${money(D.equity)}</div></div>
    <div class="stat"><div class="l">Today</div><div class="v ${cls(todayPnl)}">${money(todayPnl, 1)}</div></div>
    <div class="stat"><div class="l">All-time P&L</div><div class="v ${cls(D.equity - D.lifeline)}">${money(D.equity - D.lifeline, 1)}</div></div>
    <div class="stat"><div class="l">Win rate</div><div class="v">${D.trades.length ? Math.round(wins / D.trades.length * 100) + "%" : "—"}</div></div>
    <div class="stat"><div class="l">Trades</div><div class="v">${D.trades.length}</div></div>
    <div class="stat"><div class="l">Open now</div><div class="v">${D.open.length}</div></div>
  </div>
  <div class="bar"><div class="fill" style="width:${bar * 100}%;background:${hColor}"></div></div>
  <div class="mute small" style="margin-top:6px">Started with ${money(D.lifeline)} · dies at ${money(D.lifeline * D.death_line)}</div></div>`;
}

function moneyChart() {
  const pts = D.curve.map(c => [c[0].slice(5, 10), c[1]]);
  const marks = D.trades.map(t => ({i: D.curve.findIndex(c => c[0] >= t.exit_time), color: t.pnl >= 0 ? "var(--win)" : "var(--loss)", onclick: `openTrade(${t.id})`}));
  return `<div class="card"><b>Money over time</b> <span class="mute small">· tap a dot to see that trade</span>
  ${lineChart(pts, {color: hColor, marks, lines: [{v: D.lifeline, color: "#5b6577", label: "start"}, {v: D.lifeline * D.death_line, color: "var(--loss)", label: "death", dash: 1, soft: health > .8}]})}</div>`;
}

function filtered() {
  return T.filter(t => (view.kind === "all" || t.kind === view.kind) && (view.res === "all" || (view.res === "win") === (t.pnl > 0))
    && (!view.sym || t.sym === view.sym) && (!view.day || t.exit_time.startsWith(view.day)));
}
function tradeRow(t) {
  return `<div class="row" onclick="openTrade(${t.id})"><div><span class="sym">${esc(t.sym)}</span><span class="badge b-${t.kind}">${t.kind === "day" ? "day trade" : "long hold"}</span>
    <div class="mute small">${esc(t.entry_time.slice(5))} → ${esc(t.exit_time.slice(5))} · ${esc(t.why_out.split(":")[0].split(".")[0])}</div></div>
    <div style="text-align:right"><div class="${cls(t.pnl)}" style="font-weight:700">${money(t.pnl, 1)}</div><div class="mute small">${t.pnl_pct > 0 ? "+" : ""}${t.pnl_pct}%</div></div></div>`;
}
function chip(key, val, label) { return `<span class="chip ${view[key] === val ? "on" : ""}" onclick="setV('${key}','${val}')">${label}</span>`; }

function tabTrades() {
  const list = filtered();
  const tot = list.reduce((a, t) => a + t.pnl, 0);
  let s = `<div class="chips">${chip("kind", "all", "All")}${chip("kind", "day", "Day trades")}${chip("kind", "swing", "Long holds")}
     <span style="width:8px"></span>${chip("res", "all", "Wins + losses")}${chip("res", "win", "Wins")}${chip("res", "loss", "Losses")}</div>`;
  if (view.sym || view.day) s += `<div class="chips"><span class="chip on" onclick="view.sym=null;view.day=null;render()">${esc(view.sym || view.day)} ✕</span></div>`;
  s += `<div class="mute small" style="margin:4px 4px 2px">${list.length} trades · <span class="${cls(tot)}">${money(tot, 1)}</span></div>`;
  return s + (list.length ? list.map(tradeRow).join("") : `<div class="empty">No trades here yet.</div>`);
}
function tabDays() {
  const days = Object.entries(D.days).reverse();
  if (!days.length) return `<div class="empty">No trading days yet.</div>`;
  return days.map(([d, v]) => { const n = D.trades.filter(t => t.exit_time.startsWith(d)).length;
    const pnl = v.end != null && v.start != null ? v.end - v.start : v.pnl;
    return `<div class="row" onclick="view.day='${d}';view.sym=null;view.tab='trades';render()"><div><b>${d}</b><div class="mute small">${n} trade${n === 1 ? "" : "s"} closed</div></div>
      <div class="${cls(pnl)}" style="font-weight:700">${money(pnl, 1)}</div></div>`; }).join("");
}
function tabStocks() {
  const by = {}; D.trades.forEach(t => { const b = by[t.sym] = by[t.sym] || {pnl: 0, n: 0, w: 0}; b.pnl += t.pnl; b.n++; if (t.pnl > 0) b.w++; });
  const rows = Object.entries(by).sort((a, b) => b[1].pnl - a[1].pnl);
  if (!rows.length) return `<div class="empty">No closed trades yet.</div>`;
  const mx = Math.max(...rows.map(r => Math.abs(r[1].pnl))) || 1;
  return `<div class="mute small" style="margin:0 4px 4px">Where it makes and loses money · tap a stock</div>` + rows.map(([s, b]) => `<div class="row" onclick="view.sym='${s}';view.day=null;view.tab='trades';render()" style="display:block">
    <div style="display:flex;justify-content:space-between"><span><span class="sym">${esc(s)}</span> <span class="mute small">${b.n} trade${b.n === 1 ? "" : "s"} · ${Math.round(b.w / b.n * 100)}% wins</span></span><b class="${cls(b.pnl)}">${money(b.pnl, 1)}</b></div>
    <div class="sbar" style="width:${Math.abs(b.pnl) / mx * 100}%;background:${b.pnl >= 0 ? "var(--win)" : "var(--loss)"}"></div></div>`).join("");
}
function tabOpen() {
  let s = D.open.length ? D.open.map((p, i) => `<div class="row" onclick="openPos(${i})"><div><span class="sym">${esc(p.sym)}</span><span class="badge b-${p.kind}">${p.kind === "day" ? "day trade" : "long hold"}</span>
    <div class="mute small">since ${esc(p.entry_time.slice(5))} · in at $${p.entry.toFixed(2)} · now $${p.price.toFixed(2)}</div></div><b class="${cls(p.upnl)}">${money(p.upnl, 1)}</b></div>`).join("")
    : `<div class="empty">Not holding anything right now.</div>`;
  if (D.watch.length) s += `<div class="mute small" style="margin:14px 4px 4px">Watching today: ${D.watch.map(w => esc(w) + (D.scanned[w] ? "*" : "")).join(", ")}${Object.keys(D.scanned).length ? " <br>* found by scanning for unusual activity" : ""}</div>`;
  return s;
}
const ICON = {buy: "🟢", win: "✅", loss: "🔻", think: "💭", news: "📰", scan: "🔭", status: "❤️", birth: "🐣", death: "💀", error: "⚠️"};
function tabLog() { return `<div class="log"><ul>${D.log.slice().reverse().map(e => `<li><span class="mute small">${esc(e.t.slice(5))}</span> ${ICON[e.kind] || "•"} ${esc(e.text)}</li>`).join("")}</ul></div>`; }

function render() {
  const tabs = [["trades", "Trades"], ["days", "Days"], ["stocks", "Stocks"], ["open", `Open (${D.open.length})`], ["log", "Thoughts"]];
  const body = {trades: tabTrades, days: tabDays, stocks: tabStocks, open: tabOpen, log: tabLog}[view.tab]();
  $("#app").innerHTML = header() + moneyChart() + `<div class="tabs">${tabs.map(([k, l]) => `<span class="tab ${view.tab === k ? "on" : ""}" onclick="view.tab='${k}';render()">${l}</span>`).join("")}</div><div class="card">${body}</div>`;
}
function setV(k, v) { view[k] = v; render(); }
function closeM() { $("#modal").classList.remove("on"); }

function openTrade(id) {
  const t = D.trades.find(x => x.id === id); if (!t) return;
  const pts = (t.chart && t.chart.pts) || [];
  const key = t.chart && t.chart.unit === "day" ? 10 : 5;
  const ein = t.chart && t.chart.unit === "day" ? t.entry_time.slice(0, 10) : t.entry_time.slice(11, 16);
  const eout = t.chart && t.chart.unit === "day" ? t.exit_time.slice(0, 10) : t.exit_time.slice(11, 16);
  const near = lab => { let i = pts.findIndex(p => p[0] >= lab); return i < 0 ? pts.length - 1 : i; };
  const lines = [{v: t.entry, color: "#9aa4b5", label: "in"}];
  if (t.stop) lines.push({v: t.stop, color: "var(--loss)", label: "stop", dash: 1});
  if (t.target) lines.push({v: t.target, color: "var(--win)", label: "target", dash: 1});
  if (t.levels && t.levels.or_high) lines.push({v: t.levels.or_high, color: "var(--warn)", label: "range hi", dash: 1});
  const marks = pts.length ? [{i: near(ein), color: "var(--accent)", label: "BUY"}, {i: near(eout), color: t.pnl >= 0 ? "var(--win)" : "var(--loss)", label: "SELL"}] : [];
  const news = (t.news || []).map(n => `<div class="small" style="margin:4px 0">${n.s > 0 ? "🟢" : n.s < 0 ? "🔴" : "⚪"} ${n.u ? `<a href="${esc(n.u)}" target="_blank" rel="noopener">${esc(n.h)}</a>` : esc(n.h)}</div>`).join("");
  $("#sheet").innerHTML = `<span class="close" onclick="closeM()">×</span>
    <div><span class="sym" style="font-size:22px">${esc(t.sym)}</span><span class="badge b-${t.kind}">${t.kind === "day" ? "day trade" : "long hold"}</span></div>
    <div class="${cls(t.pnl)}" style="font-size:30px;font-weight:800;margin-top:4px">${money(t.pnl, 1)} <span style="font-size:16px">(${t.pnl_pct > 0 ? "+" : ""}${t.pnl_pct}%)</span></div>
    ${lineChart(pts, {h: 250, lines, marks, color: "#c9d3e3"})}
    <div class="grid">
      <div><b>Bought</b>${t.qty} @ $${t.entry.toFixed(2)}<br><span class="mute small">${esc(t.entry_time)}</span></div>
      <div><b>Sold</b>${t.qty} @ $${t.exit.toFixed(2)}<br><span class="mute small">${esc(t.exit_time)}</span></div>
      <div><b>Position size</b>${money(t.qty * t.entry)}</div>
      <div><b>Result vs. risk</b>${t.r != null ? (t.r > 0 ? "+" : "") + t.r + "× what it risked" : "—"}</div>
    </div>
    <div class="mute small">Why it bought</div><div class="why">${esc(t.why_in)}</div>
    <div class="mute small">Why it sold</div><div class="why">${esc(t.why_out)}</div>
    ${news ? `<div class="mute small" style="margin-top:10px">News it read</div>${news}` : ""}`;
  $("#modal").classList.add("on");
}
function openPos(i) {
  const p = D.open[i];
  $("#sheet").innerHTML = `<span class="close" onclick="closeM()">×</span>
    <div><span class="sym" style="font-size:22px">${esc(p.sym)}</span><span class="badge b-${p.kind}">${p.kind === "day" ? "day trade" : "long hold"} · open</span></div>
    <div class="${cls(p.upnl)}" style="font-size:30px;font-weight:800;margin-top:4px">${money(p.upnl, 1)}</div>
    <div class="grid"><div><b>Bought</b>${p.qty} @ $${p.entry.toFixed(2)}<br><span class="mute small">${esc(p.entry_time)}</span></div>
      <div><b>Now</b>$${p.price.toFixed(2)}</div>
      <div><b>Stop loss</b>${p.stop ? "$" + p.stop.toFixed(2) : "$" + (p.entry * (1 - D.swing_stop)).toFixed(2)}</div><div><b>Target</b>${p.target ? "$" + p.target.toFixed(2) : "trend-following"}</div></div>
    <div class="mute small">Why it bought</div><div class="why">${esc(p.why)}</div>`;
  $("#modal").classList.add("on");
}
render();
</script></body></html>"""
