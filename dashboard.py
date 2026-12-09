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
        "live_url": config.FIREBASE_URL if not state.get("title") else "",
        "mode": state.get("mode", "normal"), "repo": config.GITHUB_REPO,
        "title": state.get("title", "Lifeline"), "note": state.get("note"),
        "congress": state.get("congress", {}).get("trades", [])[:120],
        "bench": state.get("learn", {}).get("bench", {}),
        "congress_checked": state.get("congress", {}).get("checked"),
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
<title>Lifeline</title>
<link rel="icon" href="favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="apple-touch-icon.png">
<link rel="manifest" href="site.webmanifest">
<meta name="theme-color" content="#0b0e13">
<style>
:root{--bg:#0b0e13;--card:#141922;--line:#252c38;--text:#e8edf4;--mute:#8a94a6;--win:#2fbf71;--loss:#ef4f5a;--warn:#e0a63a;--accent:#7aa7ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;padding:16px 14px 60px;max-width:820px;margin:auto}
h1{font-size:22px;margin:0}.mute{color:var(--mute)}.small{font-size:12.5px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px;margin:12px 0}
.stats{display:grid;grid-template-columns:repeat(2,1fr);gap:12px}@media(min-width:620px){.stats{grid-template-columns:repeat(4,1fr)}}
.stat .v{font-size:22px;font-weight:700}.stat .l{font-size:12px;color:var(--mute)}
.bar{height:14px;background:#1d2430;border-radius:7px;overflow:hidden;margin-top:12px}.fill{height:100%;border-radius:7px}
.win{color:var(--win)}.loss{color:var(--loss)}.row .win,.row .loss,.v{white-space:nowrap}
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
.worker{display:flex;gap:14px;align-items:center}.worker svg{width:46%;max-width:230px;flex:none}
.bubble{background:#0f141c;border:1px solid var(--line);border-radius:12px;padding:9px 11px;font-size:13.5px;position:relative}
@keyframes type{0%,100%{transform:translateY(0)}50%{transform:translateY(-3px)}}
@keyframes type2{0%,100%{transform:translateY(-3px)}50%{transform:translateY(0)}}
@keyframes blink{0%,92%,100%{transform:scaleY(1)}95%{transform:scaleY(.1)}}
@keyframes zz{0%{opacity:0;transform:translate(0,0)}30%{opacity:1}100%{opacity:0;transform:translate(14px,-26px)}}
@keyframes flick{0%,100%{opacity:1}50%{opacity:.75}}
@keyframes bob{0%,100%{transform:translateY(0)}50%{transform:translateY(1.5px)}}
.armL{animation:type .28s infinite;transform-box:fill-box}.armR{animation:type2 .28s infinite;transform-box:fill-box}
.eyes{animation:blink 4s infinite;transform-origin:center;transform-box:fill-box}.zz{animation:zz 2.4s infinite}
.scr{animation:flick 1.6s infinite}.body{animation:bob 2.4s infinite}
.sleep .armL,.sleep .armR,.stopped .armL,.stopped .armR{animation:none}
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

let T, wins, todayPnl, LIVE = null;
function recompute() {
  T = D.trades.slice().reverse();
  wins = D.trades.filter(t => t.pnl > 0).length;
  todayPnl = LIVE ? LIVE.today : (D.today && D.days[D.today] && D.days[D.today].start ? D.equity - D.days[D.today].start : 0);
}

const CH = {}; let chN = 0;
function lineChart(pts, opts) {
  // pts: [[label, value]]; opts: {h, color, lines:[{v,color,label,dash,soft}], marks:[{i,color,label,onclick}], full:[labels], fmt}
  const W = 760, H = opts.h || 300, pl = 8, pr = 8, pt = 16, pb = 34;
  if (pts.length < 2) return `<div class="empty">Not enough data yet — the chart fills in as it trades.</div>`;
  const vals = pts.map(p => p[1]).concat((opts.lines || []).filter(l => l.v != null && !l.soft).map(l => l.v));
  let lo = Math.min(...vals), hi = Math.max(...vals); const pad = (hi - lo) * .1 || hi * .01; lo -= pad; hi += pad;
  const x = i => pl + i / (pts.length - 1) * (W - pl - pr), y = v => pt + (hi - v) / (hi - lo) * (H - pt - pb);
  const id = "ch" + (++chN);
  CH[id] = {pts, full: opts.full || pts.map(p => p[0]), W, H, pl, pr, pt, pb, lo, hi, fmt: opts.fmt || (v => money(v))};
  let s = `<svg id="${id}" class="chart" viewBox="0 0 ${W} ${H}" width="100%" style="touch-action:pan-y;user-select:none;-webkit-user-select:none">`;
  const used = [];
  (opts.lines || []).forEach(l => { if (l.v == null || l.v < lo || l.v > hi) return;
    let ty = y(l.v) - 7; if (used.some(u => Math.abs(u - ty) < 22)) ty = y(l.v) + 22;   // don't stack labels
    if (used.some(u => Math.abs(u - ty) < 22)) ty = null;
    if (ty != null) used.push(ty);
    s += `<line x1="${pl}" x2="${W - pr}" y1="${y(l.v)}" y2="${y(l.v)}" stroke="${l.color}" stroke-width="1.3" ${l.dash ? 'stroke-dasharray="5 4"' : ""}/>`
       + (ty != null ? `<text x="${pl + 4}" y="${ty}" fill="${l.color}" font-size="19">${esc(l.label)}</text>` : ""); });
  const d = pts.map((p, i) => (i ? "L" : "M") + x(i).toFixed(1) + "," + y(p[1]).toFixed(1)).join("");
  s += `<path d="${d}" fill="none" stroke="${opts.color || "var(--accent)"}" stroke-width="3.5" stroke-linejoin="round"/>`;
  [[0, "start"], [Math.floor((pts.length - 1) / 2), "middle"], [pts.length - 1, "end"]].forEach(([i, a]) =>
    s += `<text x="${x(i)}" y="${H - 4}" fill="var(--mute)" font-size="19" text-anchor="${a}">${esc(pts[i][0])}</text>`);
  (opts.marks || []).forEach(m => { if (m.i < 0) return; const cx = x(m.i), cy = y(pts[m.i][1]);
    s += `<g ${m.onclick ? `onclick="${m.onclick}" style="cursor:pointer"` : ""}><circle cx="${cx}" cy="${cy}" r="${m.onclick ? 10 : 8}" fill="${m.color}" stroke="#0b0e13" stroke-width="3"/>`
       + (m.label ? `<text x="${cx}" y="${cy - 15}" fill="${m.color}" font-size="18" text-anchor="${cx > W - 50 ? "end" : cx < 50 ? "start" : "middle"}" font-weight="700">${esc(m.label)}</text>` : "") + `</g>`; });
  s += `<g class="scrub" style="display:none;pointer-events:none"><line y1="${pt}" y2="${H - pb}" stroke="#e8edf4" stroke-opacity=".5" stroke-dasharray="3 3"/>
    <circle r="9" fill="#e8edf4" stroke="#0b0e13" stroke-width="3"/><rect rx="10" height="66" fill="#0f141c" stroke="#3a4352" stroke-width="2"/>
    <text class="t1" font-size="27" font-weight="700" fill="#e8edf4"></text><text class="t2" font-size="19" fill="#8a94a6"></text></g>`;
  return s + "</svg>";
}
function bindCharts(root) {
  (root || document).querySelectorAll("svg.chart").forEach(svg => {
    const c = CH[svg.id]; if (!c || svg.dataset.bound) return; svg.dataset.bound = 1;
    const g = svg.querySelector(".scrub"), n = c.pts.length;
    const show = ev => {
      const r = svg.getBoundingClientRect(), xv = (ev.clientX - r.left) / r.width * c.W;
      const i = Math.max(0, Math.min(n - 1, Math.round((xv - c.pl) / (c.W - c.pl - c.pr) * (n - 1))));
      const v = c.pts[i][1], cx = c.pl + i / (n - 1) * (c.W - c.pl - c.pr), cy = c.pt + (c.hi - v) / (c.hi - c.lo) * (c.H - c.pt - c.pb);
      const t1 = c.fmt(v), t2 = c.full[i], w = Math.max(t1.length * 16, t2.length * 10.5) + 28;
      const bx = Math.min(Math.max(cx - w / 2, 2), c.W - w - 2), by = cy - 84 < 2 ? cy + 18 : cy - 84;
      g.style.display = "";
      g.querySelector("line").setAttribute("x1", cx); g.querySelector("line").setAttribute("x2", cx);
      const ci = g.querySelector("circle"); ci.setAttribute("cx", cx); ci.setAttribute("cy", cy);
      const re = g.querySelector("rect"); re.setAttribute("x", bx); re.setAttribute("y", by); re.setAttribute("width", w);
      const a = g.querySelector(".t1"); a.setAttribute("x", bx + 14); a.setAttribute("y", by + 30); a.textContent = t1;
      const b = g.querySelector(".t2"); b.setAttribute("x", bx + 14); b.setAttribute("y", by + 55); b.textContent = t2;
    };
    const hide = () => { g.style.display = "none"; };
    let holdTimer = null, holding = false;
    svg.addEventListener("pointerdown", ev => {
      if (ev.pointerType === "mouse") { show(ev); return; }
      holdTimer = setTimeout(() => { holding = true; show(ev); }, 180);   // press and hold on phones
    });
    svg.addEventListener("pointermove", ev => { if (ev.pointerType === "mouse" || holding) show(ev); });
    svg.addEventListener("touchmove", ev => { if (holding) ev.preventDefault(); }, {passive: false});
    const end = () => { clearTimeout(holdTimer); holding = false; hide(); };
    ["pointerup", "pointercancel", "pointerleave"].forEach(t => svg.addEventListener(t, end));
    svg.addEventListener("contextmenu", ev => ev.preventDefault());
  });
}

function modeBar() {
  const rogue = D.mode === "rogue";
  const issue = want => `https://github.com/${D.repo}/issues/new?title=${want}&body=${encodeURIComponent(want === "ROGUE"
    ? "Switch Gwolf to rogue mode. (Tap Submit. Gwolf switches within about a minute while he's working, or at his next start.)"
    : "Switch Gwolf back to normal mode. (Tap Submit.)")}`;
  return `<div class="card" style="display:flex;align-items:center;justify-content:space-between;gap:12px;${rogue ? "border-color:#ef4f5a;background:#1f1215" : ""}">
    <div><div style="font-weight:700;font-size:16px">${rogue ? "😈 Rogue mode" : "😇 Normal mode"}</div>
      <div class="mute small">${rogue ? "Bigger bets (~3%/trade), up to 6% daily loss, buys into weak markets. Stop losses stay on."
        : "Careful: ~1% per trade, 2% daily loss limit, 10% cash cushion."}</div></div>
    <a href="${issue(rogue ? "NORMAL" : "ROGUE")}" target="_blank" rel="noopener" style="flex:none;text-decoration:none;padding:10px 14px;border-radius:12px;font-weight:700;
      ${rogue ? "background:#2a3446;color:#e8edf4" : "background:#ef4f5a;color:#fff"}">${rogue ? "Back to normal" : "Go rogue"}</a></div>`;
}
function header() {
  const bt = D.title !== "Lifeline";
  const pnl = D.equity - D.lifeline, ret = pnl / D.lifeline * 100;
  return `<h1 style="display:flex;align-items:center;gap:10px;flex-wrap:wrap"><img src="favicon.svg" alt="" width="34" height="34" style="border-radius:9px"><span>${esc(D.title).replace("Lifeline", 'Life<span style="color:var(--win)">line</span>')}</span> <span class="mute small">${bt ? "replay of past real days" : "paper trading · real market"}</span></h1>
  <div class="mute small">${bt ? "First day " : "Started "}${esc(D.born || "—")} · <span id="upd">${LIVE ? "" : "updated " + esc(D.updated)}</span> · <a href="${bt ? "index.html" : "backtest.html"}">${bt ? "← live bot" : "backtest →"}</a></div>
  ${D.note ? `<div class="card" style="font-size:14px">${esc(D.note)}</div>` : ""}
  ${bt ? "" : modeBar()}
  ${D.alive ? "" : `<div class="card" style="border-color:var(--loss)"><b class="loss">Stopped trading</b> <span class="mute small">on ${esc(D.died)} after losing half its money.</span></div>`}
  <div class="card"><div class="stats">
    <div class="stat"><div class="l">Money</div><div class="v">${money(D.equity)}</div></div>
    <div class="stat"><div class="l">Return</div><div class="v ${cls(ret)}">${ret >= 0 ? "+" : ""}${ret.toFixed(2)}%</div></div>
    ${bt ? `<div class="stat"><div class="l">Days tested</div><div class="v">${Object.keys(D.days).length}</div></div>` : `<div class="stat"><div class="l">Today</div><div class="v ${cls(todayPnl)}">${money(todayPnl, 1)}</div></div>`}
    <div class="stat"><div class="l">All-time P&L</div><div class="v ${cls(pnl)}">${money(pnl, 1)}</div></div>
    <div class="stat"><div class="l">Win rate</div><div class="v">${D.trades.length ? Math.round(wins / D.trades.length * 100) + "%" : "—"}</div></div>
    <div class="stat"><div class="l">Trades</div><div class="v">${D.trades.length}</div></div>
    <div class="stat"><div class="l">Open now</div><div class="v">${D.open.length}</div></div>
    <div class="stat"><div class="l">Started with</div><div class="v">${money(D.lifeline)}</div></div>
  </div></div>`;
}


function marketOpenNow() {
  const p = new Intl.DateTimeFormat("en-US", {timeZone: "America/New_York", weekday: "short", hour: "numeric", minute: "numeric", hour12: false}).formatToParts(new Date());
  const g = k => p.find(x => x.type === k).value, m = (+g("hour") % 24) * 60 + +g("minute");
  return !["Sat", "Sun"].includes(g("weekday")) && m >= 570 && m < 960;
}
function worker() {
  if (D.title !== "Lifeline") return "";
  const fresh = LIVE && Date.now() / 1000 - LIVE.t < 90;
  const mode = !D.alive ? "stopped" : fresh ? LIVE.mode : marketOpenNow() ? "work" : "sleep";
  const up = todayPnl >= 0, col = up ? "#2fbf71" : "#ef4f5a";
  const last = D.log.slice().reverse().find(e => !["status"].includes(e.kind));
  const say = mode === "stopped" ? "Out of money. I'm done trading for good."
    : mode === "sleep" ? (D.trades.length ? `Market's closed. Resting up. ${todayPnl ? "Today: " + money(todayPnl, 1) + "." : ""}` : "Market's closed. Resting up for the next trading day.")
    : last ? last.text : "Watching the market...";
  const mouth = mode === "stopped" || (!up && mode === "work") ? "M-5 6 Q0 2 5 6" : "M-5 4 Q0 8 5 4";
  const chart = up ? "8,40 18,34 28,37 38,26 48,29 58,18 68,20 78,10" : "8,12 18,18 28,15 38,26 48,23 58,32 68,30 78,40";
  return `<div class="card"><div class="worker ${mode === "work" ? "" : mode}">
  <svg viewBox="0 0 220 170" aria-label="Gwolf, the Lifeline worker">
    <rect x="0" y="150" width="220" height="20" fill="#141922"/>
    <rect x="70" y="112" width="150" height="8" rx="2" fill="#5b4632"/><rect x="200" y="120" width="8" height="32" fill="#4a3928"/>
    ${mode === "stopped" ? "" : `<polygon class="${mode === "work" ? "scr" : ""}" points="145,52 145,102 104,92 104,64" fill="url(#glow)" opacity="${mode === "sleep" ? .15 : .55}"/>`}
    <defs><linearGradient id="glow" x1="1" y1="0" x2="0" y2="0"><stop offset="0" stop-color="#9cc0ff" stop-opacity=".35"/><stop offset="1" stop-color="#9cc0ff" stop-opacity="0"/></linearGradient></defs>
    <g transform="rotate(-6 152 78)">
      <rect x="146" y="46" width="9" height="62" rx="3" fill="#2a3240" stroke="#465062" stroke-width="2"/>
      <rect x="144" y="48" width="3" height="58" rx="1.5" fill="${mode === "stopped" ? "#1a1f28" : "#bcd4ff"}" opacity="${mode === "sleep" ? .4 : 1}"/>
      <rect x="155" y="66" width="8" height="18" rx="3" fill="#323b4a"/>
    </g>
    <rect x="160" y="80" width="6" height="32" rx="2" fill="#3a4352"/><rect x="146" y="108" width="34" height="5" rx="2.5" fill="#3a4352"/>
    <rect x="96" y="108" width="40" height="5" rx="2" fill="#2c3440"/>
    <rect x="168" y="120" width="30" height="11" rx="2" fill="#c9a24a"/><text x="183" y="128.5" font-size="7" font-weight="800" text-anchor="middle" fill="#2a2018">GWOLF</text>
    <rect x="22" y="128" width="46" height="8" rx="3" fill="#30384a"/><rect x="42" y="136" width="5" height="16" fill="#30384a"/>
    <rect x="16" y="78" width="10" height="54" rx="4" fill="#30384a"/>
    <g class="body" ${mode === "sleep" ? 'transform="rotate(6 50 110)"' : ""}>
      <rect x="28" y="82" width="38" height="46" rx="12" fill="#7aa7ff"/>
      <rect x="46" y="124" width="40" height="10" rx="5" fill="#2b3a5a"/><rect x="80" y="124" width="9" height="26" rx="4" fill="#2b3a5a"/>
      <g transform="translate(48,${mode === "sleep" ? 70 : 64})">
        <circle r="17" fill="#f1c7a0"/><path d="M-17 -3 Q-16 -20 0 -19 Q16 -20 17 -4 Q10 -12 0 -11 Q-10 -12 -17 -3Z" fill="#2a2018"/>
        ${D.mode === "rogue" ? '<path d="M-17.5 -6 Q0 -13 17.5 -7 L17.5 -2 Q0 -8 -17.5 -1Z" fill="#e0353f"/><path d="M-17 -4 l-9 -4 l2 7z" fill="#e0353f"/><path d="M3 -6 l6 3 M12 -4 l5 -2" stroke="#2a2018" stroke-width="1.6" stroke-linecap="round"/>' : ""}
        ${mode === "sleep" ? '<path d="M1 -1 h6 M10 -1 h5" stroke="#2a2018" stroke-width="2" stroke-linecap="round"/>'
          : `<g class="eyes"><circle cx="5" cy="-1" r="2" fill="#2a2018"/><circle cx="12" cy="-1" r="2" fill="#2a2018"/></g>`}
        <path d="${mouth}" transform="translate(8,4)" fill="none" stroke="#2a2018" stroke-width="1.8" stroke-linecap="round"/>
        ${!up && mode === "work" ? '<path d="M-12 -8 q-3 5 0 7 q3 -2 0 -7z" fill="#7fd0ff"/>' : ""}
      </g>
      <rect class="armL" x="58" y="94" width="44" height="9" rx="4.5" fill="#6993e6"/>
      <rect class="armR" x="56" y="102" width="46" height="9" rx="4.5" fill="#7aa7ff"/>
    </g>
    ${mode === "sleep" ? '<g fill="#8a94a6" font-weight="700"><text class="zz" x="66" y="48" font-size="12">z</text><text class="zz" x="72" y="40" font-size="15" style="animation-delay:.8s">z</text><text class="zz" x="78" y="32" font-size="18" style="animation-delay:1.6s">Z</text></g>' : ""}
  </svg>
  <div style="flex:1"><div class="mute small" style="margin-bottom:5px"><b style="color:var(--text);font-size:15px">Gwolf</b>${D.mode === "rogue" ? ' <span style="color:#ef4f5a;font-weight:700">😈 ROGUE</span>' : ""} · ${mode === "work" ? "🟢 Working" : mode === "sleep" ? "🌙 Off the clock" : "⚫ Stopped"}${mode === "work" ? ` · watching ${D.watch.length} stocks · ${D.open.length} open` : ""}</div>
    <div class="bubble">${esc(say)}</div></div>
  </div></div>`;
}
function moneyChart() {
  const nice = t => { const dt = new Date(t.replace(" ", "T")); return isNaN(dt) ? t : dt.toLocaleString("en-US", {month: "short", day: "numeric", hour: "numeric", minute: "2-digit"}); };
  const pts = D.curve.map(c => [new Date(c[0].replace(" ", "T")).toLocaleDateString("en-US", {month: "short", day: "numeric"}), c[1]]);
  const marks = D.trades.map(t => ({i: D.curve.findIndex(c => c[0] >= t.exit_time), color: t.pnl >= 0 ? "var(--win)" : "var(--loss)", onclick: `openTrade(${t.id})`}));
  return `<div class="card"><b>Money over time</b> <span class="mute small">· hold the line to see the money · tap a dot for that trade</span>
  ${lineChart(pts, {color: D.equity >= D.lifeline ? "var(--win)" : "var(--loss)", marks, full: D.curve.map(c => nice(c[0])),
     lines: [{v: D.lifeline, color: "#5b6577", label: "start $" + Math.round(D.lifeline).toLocaleString()}]})}</div>`;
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
  const today = new Date().toISOString().slice(0, 10), benched = Object.entries(D.bench || {}).filter(([, u]) => u > today);
  if (benched.length) s += `<div class="mute small" style="margin:14px 4px 4px">🪑 Benched (kept losing): ${benched.map(([k, u]) => esc(k) + " until " + esc(u.slice(5))).join(", ")}</div>`;
  if (D.watch.length) s += `<div class="mute small" style="margin:14px 4px 4px">Watching today: ${D.watch.map(w => esc(w) + (D.scanned[w] ? "*" : "")).join(", ")}${Object.keys(D.scanned).length ? " <br>* found by scanning for unusual activity" : ""}</div>`;
  return s;
}
const ICON = {buy: "🟢", win: "✅", loss: "🔻", think: "💭", news: "📰", scan: "🔭", status: "📊", birth: "🚀", death: "🛑", congress: "🏛️", learn: "🧠", mode: "🎛️", error: "⚠️"};
function tabCongress() {
  const picks = Object.entries(D.scanned).filter(([, v]) => v.startsWith("Congress"));
  let s = `<div class="mute small" style="margin:0 4px 8px">Stock trades House members disclosed. They can report up to 45 days late, so Lifeline only <b>watches</b> what they bought and trades it only if its own rules fire.${D.congress_checked ? " Last checked " + esc(D.congress_checked) + "." : ""}</div>`;
  if (picks.length) s += `<div class="chips" style="margin:0 4px 8px">${picks.map(([k, v]) => `<span class="chip on">${esc(k)} · ${esc(v.replace("Congress: ", ""))}</span>`).join("")}</div>`;
  if (!D.congress.length) return s + `<div class="empty">No new filings read yet. It checks every trading morning.</div>`;
  return s + D.congress.map(r => { const late = r.trade_date && r.filed ? Math.round((new Date(r.filed) - new Date(r.trade_date)) / 864e5) : null;
    return `<div class="row" style="cursor:default"><div><span class="sym">${esc(r.ticker)}</span>
      <span class="badge" style="background:${r.type === "buy" ? "#14361f;color:#5fe08f" : r.type === "sell" ? "#3d1518;color:#ff8a92" : "#252c38;color:#aab"}">${r.type}${r.partial ? " (part)" : ""}${r.asset === "option" ? " · option" : ""}</span>
      <div class="mute small">${esc(r.member)}${r.owner ? " (" + esc(r.owner) + ")" : ""} · traded ${esc(r.trade_date)}${late != null ? ` · reported ${late}d later` : ""}</div></div>
      <div style="text-align:right"><div class="small">${esc(r.amount)}</div>${r.url ? `<a class="small" href="${esc(r.url)}" target="_blank" rel="noopener">filing</a>` : ""}</div></div>`; }).join("");
}
function oddsBox(o) {
  if (!o) return "";
  const h = o.history || {}, m = o.sim;
  return `<div class="mute small" style="margin-top:10px">Time Machine (checked before buying)</div><div class="why">
    ${h.n ? `<b>History</b> (${esc(o.scope)}): this setup fired ${h.n}× — ${h.wins} hit target, ${h.stops} hit stop, ${h.closes} closed at the bell. Avg <span class="${cls(h.avg_r)}">${h.avg_r > 0 ? "+" : ""}${(+h.avg_r).toFixed(2)}R</span> per trade.` : "Not enough history to judge yet."}
    ${m ? `<br><b>Simulation</b> (${m.runs.toLocaleString()} replays of the rest of the day): target first ${m.target_pct}%, stop first ${m.stop_pct}%, still open at close ${m.open_pct}%.` : ""}</div>`;
}
function tabLog() { return `<div class="log"><ul>${D.log.slice().reverse().map(e => `<li><span class="mute small">${esc(e.t.slice(5))}</span> ${ICON[e.kind] || "•"} ${esc(e.text)}</li>`).join("")}</ul></div>`; }

function render() {
  recompute();
  const tabs = [["trades", "Trades"], ["days", "Days"], ["stocks", "Stocks"], ["open", `Open (${D.open.length})`], ["congress", "Congress"], ["log", "Thoughts"]]
    .filter(([k]) => D.title === "Lifeline" || !["open", "congress"].includes(k));
  const body = {trades: tabTrades, days: tabDays, stocks: tabStocks, open: tabOpen, congress: tabCongress, log: tabLog}[view.tab]();
  $("#app").innerHTML = header() + worker() + moneyChart() + `<div class="tabs">${tabs.map(([k, l]) => `<span class="tab ${view.tab === k ? "on" : ""}" onclick="view.tab='${k}';render()">${l}</span>`).join("")}</div><div class="card">${body}</div>`;
  bindCharts($("#app"));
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
    ${lineChart(pts, {h: 320, lines, marks, color: "#c9d3e3", fmt: v => "$" + v.toFixed(2)})}
    <div class="grid">
      <div><b>Bought</b>${t.qty} @ $${t.entry.toFixed(2)}<br><span class="mute small">${esc(t.entry_time)}</span></div>
      <div><b>Sold</b>${t.qty} @ $${t.exit.toFixed(2)}<br><span class="mute small">${esc(t.exit_time)}</span></div>
      <div><b>Position size</b>${money(t.qty * t.entry)}</div>
      <div><b>Result vs. risk</b>${t.r != null ? (t.r > 0 ? "+" : "") + t.r + "× what it risked" : "—"}</div>
    </div>
    <div class="mute small">Why it bought</div><div class="why">${esc(t.why_in)}</div>
    <div class="mute small">Why it sold</div><div class="why">${esc(t.why_out)}</div>
    ${oddsBox(t.odds)}
    ${news ? `<div class="mute small" style="margin-top:10px">News it read</div>${news}` : ""}`;
  $("#modal").classList.add("on");
  bindCharts($("#sheet"));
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

// ---------- live updates (Firebase) ----------
function applyLive(s) {
  if (!s || !s.t) return;
  LIVE = s;
  D.equity = s.equity; D.alive = s.alive; if (s.mode) D.mode = s.mode; D.open = s.open || []; D.watch = s.watch || D.watch;
  const seen = new Set(D.log.map(e => e.t + e.text));
  (s.log || []).forEach(e => { if (!seen.has(e.t + e.text)) D.log.push(e); });
  const ids = new Set(D.trades.map(t => t.id));
  (s.recent || []).forEach(t => { if (!ids.has(t.id)) D.trades.push(Object.assign({chart: {pts: []}}, t)); });
  if (!document.querySelector("#modal.on")) render();
}
function tick() {
  const el = document.getElementById("upd"); if (!el) return;
  if (LIVE) { const ago = Math.max(0, Math.round(Date.now() / 1000 - LIVE.t));
    el.innerHTML = ago < 90 ? `<b style="color:var(--win)">● LIVE</b> · ${ago}s ago` : `last live update ${Math.round(ago / 60)} min ago`; }
}
if (D.live_url) {
  try {
    const es = new EventSource(D.live_url.replace(/\/$/, "") + "/live.json");
    es.addEventListener("put", e => { const m = JSON.parse(e.data); if (m.path === "/") applyLive(m.data); });
  } catch (e) {}
}
setInterval(tick, 1000);
// full page refresh (new charts, history): every 2 min without live, every 15 min with it — never while a trade is open on screen
setInterval(() => { if (!document.querySelector("#modal.on")) location.reload(); }, D.live_url ? 900000 : 120000);
render();
</script></body></html>"""
