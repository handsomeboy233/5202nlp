#!/usr/bin/env python3
"""Interactive meeting-room dashboard - local only, standard library only.

This is a *read-only* view over the records written by booking_system.py.
It never modifies the JSON store: it simply calls
booking_system.load_store(path) so the dashboard and the CLI always read the
SAME file (bookings.json by default, or whatever --data points at).

Usage
-----
    python3 dashboard.py
    python3 dashboard.py --data team.json --port 8765

Then open the printed URL (http://127.0.0.1:8765/) in a browser.

Data semantics (also stated in the page itself):
  * Only bookings whose date falls inside the inclusive [start, end] range
    are considered.
  * "How often booked" and "time reserved" count ONLY status == "confirmed".
  * Cancellation statistics count ONLY status == "cancelled" (in range).
    Cancelled bookings never contribute reserved time or utilisation.
  * Reserved minutes = end - start of the booking ('HH:MM' strings).
  * Utilisation % = reserved minutes / (9 office hours * days in range).
  * Malformed records are skipped defensively.

Standard library only: http.server, json, urllib.parse, datetime, collections.
"""

import argparse
import json
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import booking_system as engine  # reuse the existing engine, never modify it

OFFICE_HOURS_PER_DAY = 9  # 09:00-18:00
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
HOURS = list(range(9, 18))  # possible booking start hours


def load_records(data_path):
    """Read the shared JSON store through the engine's loader."""
    store = engine.load_store(data_path)
    rooms = [r for r in store.get("rooms", []) if isinstance(r, dict)]
    bookings = [b for b in store.get("bookings", []) if isinstance(b, dict)]
    return rooms, bookings


def booking_minutes(booking):
    """Reserved minutes from 'HH:MM' start/end; None if the record is odd."""
    try:
        start = engine.parse_clock(booking.get("start"))
        end = engine.parse_clock(booking.get("end"))
    except Exception:
        return None
    return max(0, (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute))


def booking_date(booking):
    """Parsed date of a record, or None when malformed."""
    try:
        return date.fromisoformat(str(booking.get("date")))
    except (ValueError, TypeError):
        return None


def compute_stats(rooms, bookings, start_d, end_d, room_filter=None):
    """Build the whole stats payload for the inclusive [start_d, end_d] range."""
    days = (end_d - start_d).days + 1
    available_minutes = max(0, days) * OFFICE_HOURS_PER_DAY * 60

    room_names = [str(r.get("name")) for r in rooms]
    capacities = {str(r.get("name")): r.get("capacity") for r in rooms}
    if room_filter:
        wanted = room_filter.strip().lower()
        room_names = [n for n in room_names if n.lower() == wanted]

    per_room = {name: {"confirmed": 0, "minutes": 0, "cancelled": 0}
                for name in room_names}
    weekday_counts = {w: 0 for w in WEEKDAYS}
    hour_counts = {h: 0 for h in HOURS}
    per_date_counts = defaultdict(int)
    total_confirmed = total_cancelled = total_minutes = 0

    for b in bookings:
        d = booking_date(b)
        if d is None or d < start_d or d > end_d:
            continue  # outside the inclusive range (or malformed date)
        name = str(b.get("room"))
        if room_filter and name.lower() != room_filter.strip().lower():
            continue
        status = b.get("status")
        if status == engine.CANCELLED:
            total_cancelled += 1
            if name in per_room:
                per_room[name]["cancelled"] += 1
            continue
        if status != engine.CONFIRMED:
            continue  # unknown status: ignore rather than guess

        mins = booking_minutes(b)
        if mins is None:
            continue  # malformed times: skip
        total_confirmed += 1
        total_minutes += mins
        per_date_counts[d.isoformat()] += 1
        weekday_counts[WEEKDAYS[d.weekday()]] += 1
        try:
            start_h = engine.parse_clock(b.get("start")).hour
        except Exception:
            start_h = None
        if start_h in hour_counts:
            hour_counts[start_h] += 1
        if name in per_room:
            per_room[name]["confirmed"] += 1
            per_room[name]["minutes"] += mins

    per_room_list = []
    for name in room_names:
        row = per_room[name]
        util = (row["minutes"] / available_minutes * 100.0) if available_minutes else 0.0
        per_room_list.append({
            "room": name,
            "capacity": capacities.get(name),
            "confirmed": row["confirmed"],
            "reserved_minutes": row["minutes"],
            "reserved_hours": round(row["minutes"] / 60.0, 2),
            "utilisation_pct": round(util, 1),
            "cancelled": row["cancelled"],
        })

    busiest_dates = sorted(
        ({"date": d, "count": c} for d, c in per_date_counts.items()),
        key=lambda r: (-r["count"], r["date"]),
    )
    timeseries = []
    for i in range(days):
        d = (start_d + timedelta(days=i)).isoformat()
        timeseries.append({"date": d, "count": per_date_counts.get(d, 0)})

    total_recorded = total_confirmed + total_cancelled
    cancel_rate = (total_cancelled / total_recorded * 100.0) if total_recorded else 0.0
    return {
        "range": {"start": start_d.isoformat(), "end": end_d.isoformat(), "days": days},
        "room_filter": room_filter or None,
        "totals": {
            "confirmed": total_confirmed,
            "cancelled": total_cancelled,
            "reserved_minutes": total_minutes,
            "reserved_hours": round(total_minutes / 60.0, 2),
            "cancellation_rate_pct": round(cancel_rate, 1),
            "available_minutes": available_minutes,
        },
        "per_room": per_room_list,
        "busiest_weekdays": [{"weekday": w, "count": weekday_counts[w]} for w in WEEKDAYS],
        "busiest_dates": busiest_dates,
        "busiest_hours": [{"hour": h, "count": hour_counts[h]} for h in HOURS],
        "timeseries": timeseries,
    }


def build_insights(stats):
    """Human-readable findings derived from the actual numbers."""
    tips = []
    rows = [r for r in stats["per_room"] if r["confirmed"] or r["cancelled"]]
    totals = stats["totals"]

    if not rows:
        return ["No bookings in this range yet, so there is nothing to compare. "
                "Widen the date range or record some bookings first."]

    by_util = sorted(rows, key=lambda r: r["utilisation_pct"])
    low, high = by_util[0], by_util[-1]
    if high["utilisation_pct"] >= 70 and low["utilisation_pct"] < 30 and high is not low:
        tips.append(
            "%s is at %s%% utilisation vs %s at %s%% - consider moving smaller "
            "meetings from %s to %s."
            % (low["room"], low["utilisation_pct"], high["room"],
               high["utilisation_pct"], high["room"], low["room"]))
    elif high["utilisation_pct"] >= 70:
        tips.append("%s is heavily used at %s%% utilisation - it may need more "
                    "capacity or a second room at peak times."
                    % (high["room"], high["utilisation_pct"]))
    else:
        # No %-formatting on this string, so a literal % is correct.
        tips.append("No room exceeds 70% utilisation in this range; current "
                    "allocation looks comfortable.")

    busy_rooms = [r for r in rows if r["utilisation_pct"] < 30]
    if busy_rooms:
        under = ", ".join("%s (%s%%)" % (r["room"], r["utilisation_pct"])
                          for r in busy_rooms)
        tips.append("Underused (<30%%): %s." % under)
    heavy = [r for r in rows if r["utilisation_pct"] > 70]
    if heavy:
        tips.append("Heavily used (>70%%) at %s." %
                    ", ".join("%s (%s%%)" % (r["room"], r["utilisation_pct"])
                              for r in heavy))

    wk = max(stats["busiest_weekdays"], key=lambda r: r["count"])
    if wk["count"]:
        tips.append("Busiest weekday: %s with %d confirmed booking(s)."
                    % (wk["weekday"], wk["count"]))
    hrs = [h for h in stats["busiest_hours"] if h["count"]]
    if hrs:
        top = max(hrs, key=lambda h: h["count"])
        tips.append("Busiest start hour: %02d:00-%02d:00 (%d booking(s)) - keep "
                    "that slot free for priority meetings."
                    % (top["hour"], top["hour"] + 1, top["count"]))

    if totals["cancelled"]:
        tips.append("%d cancellation(s) in range, a %s%% cancellation rate - "
                    "cancelled slots are already released back to the pool."
                    % (totals["cancelled"], totals["cancellation_rate_pct"]))
    else:
        tips.append("No cancellations in this range.")
    return tips


PAGE_CSS = """
 body{font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;margin:0;
      background:#f5f6f8;color:#1d2430}
 header{background:#1f2a44;color:#fff;padding:14px 22px}
 header h1{margin:0;font-size:19px;font-weight:600}
 header p{margin:4px 0 0;font-size:12px;opacity:.82}
 main{max-width:1080px;margin:0 auto;padding:18px 22px 60px}
 .filters{background:#fff;border:1px solid #dfe3ea;border-radius:10px;padding:14px;
          display:flex;flex-wrap:wrap;gap:14px;align-items:flex-end;margin-bottom:16px}
 label{font-size:12px;font-weight:600;color:#4a5568;display:block;margin-bottom:4px}
 input[type=date],select{padding:6px 8px;border:1px solid #c8cfda;border-radius:6px;
          font-size:13px;background:#fff}
 .quick{display:flex;gap:6px;flex-wrap:wrap}
 button{border:1px solid #c8cfda;background:#fff;border-radius:6px;padding:6px 10px;
        font-size:12px;cursor:pointer}
 button:hover{background:#eef2f8}
 button.primary{background:#2b5fd9;border-color:#2b5fd9;color:#fff}
 .kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;
       margin-bottom:16px}
 .kpi{background:#fff;border:1px solid #dfe3ea;border-radius:10px;padding:12px 14px}
 .kpi .v{font-size:24px;font-weight:700;margin-top:4px}
 .kpi .l{font-size:11px;text-transform:uppercase;letter-spacing:.4px;color:#6b7280}
 .card{background:#fff;border:1px solid #dfe3ea;border-radius:10px;padding:14px 16px;
       margin-bottom:16px}
 .card h2{margin:0 0 10px;font-size:14px;font-weight:600}
 .row{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px}
 .bar{display:flex;align-items:center;gap:8px;margin:5px 0;font-size:12px}
 .bar .name{width:74px;color:#374151;flex:none}
 .bar .track{flex:1;background:#eef1f6;border-radius:4px;height:16px;overflow:hidden}
 .bar .fill{height:100%;border-radius:4px;background:#2b5fd9}
 .bar .val{width:66px;text-align:right;color:#4b5563;flex:none}
 .fill.heavy{background:#d9534f}.fill.under{background:#e0a63a}.fill.ok{background:#2e9e5b}
 .legend{font-size:11px;color:#6b7280;margin-top:8px;display:flex;gap:14px;flex-wrap:wrap}
 .dot{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:4px}
 .heat{display:grid;grid-template-columns:repeat(9,1fr);gap:4px;font-size:10px}
 .cell{padding:8px 2px;border-radius:4px;text-align:center}
 .tip{background:#fff8e6;border:1px solid #f0d79a;border-radius:10px;padding:12px 16px;
      margin-bottom:16px}
 .tip h2{margin:0 0 8px;font-size:13px;font-weight:600}
 .tip li{font-size:13px;margin:5px 0;line-height:1.45}
 .note{font-size:11px;color:#6b7280;line-height:1.5}
 table{border-collapse:collapse;width:100%;font-size:12px}
 th,td{text-align:left;padding:5px 6px;border-bottom:1px solid #eef1f6}
 th{color:#6b7280;font-weight:600;font-size:11px;text-transform:uppercase}
 .err{background:#fdecea;border:1px solid #f5c2c0;color:#8a1f1b;padding:10px 14px;
      border-radius:8px;font-size:13px;margin-bottom:14px;display:none}
 .empty{color:#6b7280;font-size:12px;font-style:italic}
"""


PAGE_BODY = """
<header><h1>Meeting room dashboard</h1>
<p>Read-only view of the booking records &middot; Hong Kong time &middot; office hours
09:00-18:00 &middot; usage counts only <b>confirmed</b> bookings; cancelled bookings
are reported separately and never reserve time.</p></header>
<main>
<div class="err" id="err"></div>
<div class="filters">
  <div><label for="start">From</label><input type="date" id="start"></div>
  <div><label for="end">To</label><input type="date" id="end"></div>
  <div><label for="room">Room</label><select id="room"></select></div>
  <div class="quick">
    <button data-quick="7">Last 7 days</button>
    <button data-quick="30">Last 30 days</button>
    <button data-quick="month">This month</button>
    <button data-quick="all">All records</button>
  </div>
  <div><button class="primary" id="apply">Apply</button></div>
</div>
<div id="out"></div>
<p class="note">Only bookings dated inside the selected range are counted.
Reserved time is end&minus;start per booking. Utilisation = reserved minutes /
(9 office hours &times; days in range). Cancelled bookings never contribute usage or
utilisation, which is why cancelling a booking frees the slot.</p>
</main>
"""


PAGE_JS = """
const $ = id => document.getElementById(id);
const WEEK = ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"];
const today = new Date();
const iso = d => d.toISOString().slice(0,10);

function err(msg){
  const el = $("err");
  if(!msg){ el.style.display = "none"; return; }
  el.textContent = msg; el.style.display = "block";
}

function bar(label, valueText, pct, cls){
  const w = Math.max(0, Math.min(100, pct));
  return '<div class="bar"><span class="name">' + esc(label) + '</span>' +
         '<span class="track"><span class="fill ' + (cls||'') +
         '" style="width:' + w + '%"></span></span>' +
         '<span class="val">' + esc(valueText) + '</span></div>';
}
function esc(s){ return String(s).replace(/[&<>"]/g, c =>
  ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c])); }

function render(d){
  const t = d.totals, rows = d.per_room;
  const busiestWd = d.busiest_weekdays.reduce((a,b)=> b.count>a.count?b:a,
                     {weekday:"-",count:0});
  let html = '<div class="kpis">' +
    kpi(t.confirmed, "Confirmed bookings") +
    kpi(t.reserved_hours + " h", "Total reserved time") +
    kpi(t.cancellation_rate_pct + "%", "Cancellation rate (" + t.cancelled + " cancelled)") +
    kpi(busiestWd.count ? busiestWd.weekday : "-", "Busiest weekday") +
    '</div>';
  html += '<div class="tip"><h2>What the numbers suggest</h2><ul id="tips"></ul></div>';
  html += '<div class="row">';
  html += '<div class="card"><h2>Bookings per room</h2>' +
          (rows.length ? roomBars(rows) : '<p class="empty">No rooms.</p>') + '</div>';
  html += '<div class="card"><h2>Utilisation % per room</h2>' + utilBars(rows) +
          '<div class="legend">' + legend() + '</div></div>';
  html += '</div><div class="row">';
  html += '<div class="card"><h2>Busiest weekday</h2>' + weekdayBars(d) + '</div>';
  html += '<div class="card"><h2>Peak days</h2>' + peakDays(d) + '</div>';
  html += '</div>';
  html += '<div class="card"><h2>Busiest start hours (heat map)</h2>' +
          heat(d) + '</div>';
  html += '<div class="card"><h2>Bookings per day</h2>' + timeline(d) + '</div>';
  $("out").innerHTML = html;
  $("tips").innerHTML = (d.insights||[]).map(s => '<li>' + esc(s) + '</li>').join("");
}
function kpi(v,l){ return '<div class="kpi"><div class="l">' + l +
  '</div><div class="v">' + esc(v) + '</div></div>'; }
function legend(){ return '<span><i class="dot" style="background:#2e9e5b"></i>normal (30-70%)</span>' +
  '<span><i class="dot" style="background:#d9534f"></i>heavily used (&gt;70%)</span>' +
  '<span><i class="dot" style="background:#e0a63a"></i>underused (&lt;30%)</span>'; }

function roomBars(rows){
  const max = Math.max(1, ...rows.map(r => r.confirmed));
  return rows.map(r => bar(r.room, r.confirmed, r.confirmed/max*100, "")).join("") +
         '<div class="legend">Bar length = confirmed bookings in range.</div>';
}
function utilBars(rows){
  if(!rows.length) return '<p class="empty">No rooms.</p>';
  return rows.map(r => {
    const c = r.utilisation_pct > 70 ? "heavy" : (r.utilisation_pct < 30 ? "under" : "ok");
    const extra = r.cancelled ? " (" + r.cancelled + " cancelled)" : "";
    return bar(r.room, r.utilisation_pct + "%", r.utilisation_pct, c) +
           '<div class="legend" style="margin:0 0 6px 82px">' + r.confirmed +
           ' booking(s), ' + r.reserved_hours + ' h' + extra + '</div>';
  }).join("");
}
"""


PAGE_JS2 = """
function weekdayBars(d){
  const max = Math.max(1, ...d.busiest_weekdays.map(r => r.count));
  if(!d.busiest_weekdays.some(r => r.count))
    return '<p class="empty">No confirmed bookings in range.</p>';
  return d.busiest_weekdays.map(r =>
    bar(r.weekday, r.count, r.count/max*100, "")).join("");
}
function peakDays(d){
  if(!d.busiest_dates.length) return '<p class="empty">No confirmed bookings in range.</p>';
  const top = d.busiest_dates.slice(0, 8);
  return '<table><tr><th>Date</th><th>Confirmed bookings</th></tr>' +
    top.map(r => '<tr><td>' + r.date + '</td><td>' + r.count + '</td></tr>').join("") +
    '</table>';
}
function heat(d){
  const max = Math.max(1, ...d.busiest_hours.map(r => r.count));
  if(!d.busiest_hours.some(r => r.count))
    return '<p class="empty">No confirmed bookings in range.</p>';
  let out = '<div class="heat">';
  out += d.busiest_hours.map(r => '<div><b>' + String(r.hour).padStart(2,"0") +
    'h</b></div>').join("");
  out += d.busiest_hours.map(r => {
    const a = r.count / max;            // 0..1 -> light to deep blue
    const bg = r.count ? 'rgba(43,95,217,' + (0.15 + 0.75*a).toFixed(2) + ')'
                       : '#eef1f6';
    const col = a > 0.55 ? '#fff' : '#1d2430';
    return '<div class="cell" style="background:' + bg + ';color:' + col +
           '" title="' + r.count + ' booking(s) starting at ' +
           String(r.hour).padStart(2,"0") + ':00">' + r.count + '</div>';
  }).join("");
  return out + '</div><div class="legend">Cell = number of confirmed bookings whose ' +
         'start hour is that column.</div>';
}
function timeline(d){
  if(!d.timeseries.length) return '<p class="empty">No dates in range.</p>';
  const max = Math.max(1, ...d.timeseries.map(r => r.count));
  return '<div style="display:flex;align-items:flex-end;gap:2px;height:90px">' +
    d.timeseries.map(r => {
      const h = Math.round(r.count / max * 88);
      return '<div title="' + r.date + ': ' + r.count + ' booking(s)" ' +
        'style="flex:1;background:#2b5fd9;border-radius:2px 2px 0 0;' +
        'height:' + Math.max(r.count ? 3 : 0, h) + 'px"></div>';
    }).join("") + '</div><div class="legend">' + d.timeseries[0].date + ' to ' +
    d.timeseries[d.timeseries.length-1].date + ' (hover a bar for details).</div>';
}
"""


PAGE_JS3 = """
function params(){
  const q = new URLSearchParams({start: $("start").value, end: $("end").value});
  if($("room").value) q.set("room", $("room").value);
  return q.toString();
}
async function refresh(){
  err("");
  try{
    const r = await fetch("/api/stats?" + params());
    const body = await r.json().catch(() => ({}));
    if(!r.ok){ err(body.error || ("Request failed (" + r.status + ")")); return; }
    render(body);
  }catch(e){ err("Could not load statistics: " + e); }
}
function setRange(days, mode){
  if(mode === "all"){ $("start").value = body_start; $("end").value = body_end; }
  else if(mode === "month"){
    $("start").value = iso(new Date(today.getFullYear(), today.getMonth(), 1));
    $("end").value = iso(new Date(today.getFullYear(), today.getMonth()+1, 0));
  } else {
    const end = new Date(today); const s = new Date(today);
    s.setDate(s.getDate() - (days - 1));
    $("start").value = iso(s); $("end").value = iso(end);
  }
  refresh();
}
let body_start = "", body_end = "";
async function init(){
  const meta = await (await fetch("/api/meta")).json();
  body_start = meta.min_date || iso(new Date(today.getFullYear(),
              today.getMonth(), 1));
  body_end = meta.max_date || iso(today);
  $("start").value = body_start;
  $("end").value = body_end;
  $("room").innerHTML = '<option value="">All rooms</option>' +
    meta.rooms.map(r => '<option value="' + esc(r) + '">' + esc(r) +
      '</option>').join("");
  document.querySelectorAll("[data-quick]").forEach(b => {
    b.onclick = () => setRange(parseInt(b.dataset.quick,10), b.dataset.quick);
  });
  $("apply").onclick = refresh;
  $("start").onchange = refresh;
  $("end").onchange = refresh;
  $("room").onchange = refresh;
  refresh();
}
init();
"""


def build_page():
    return ("<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<title>Meeting room dashboard</title><style>" + PAGE_CSS +
            "</style></head><body>" + PAGE_BODY +
            "<script>" + PAGE_JS + PAGE_JS2 + PAGE_JS3 + "</script></body></html>")


def parse_range(qs):
    """Validate start/end/room from the query string; raise ValueError if bad."""
    def one(key):
        return (qs.get(key) or [""])[0].strip()

    start_s, end_s, room = one("start"), one("end"), one("room")

    def to_date(text, label):
        if not text:
            raise ValueError("Missing %s date (expected YYYY-MM-DD)." % label)
        try:
            return date.fromisoformat(text)
        except ValueError:
            raise ValueError("Invalid %s date %r - expected YYYY-MM-DD."
                             % (label, text))

    start_d = to_date(start_s, "start")
    end_d = to_date(end_s, "end")
    if end_d < start_d:
        raise ValueError("End date %s is before start date %s."
                         % (end_d.isoformat(), start_d.isoformat()))
    if (end_d - start_d).days > 3660:
        raise ValueError("Range too large (max 10 years).")
    return start_d, end_d, (room or None)


def stats_payload(data_path, qs):
    """Compute the /api/stats payload; may raise ValueError for bad input."""
    rooms, bookings = load_records(data_path)
    start_d, end_d, room = parse_range(qs)
    stats = compute_stats(rooms, bookings, start_d, end_d, room)
    stats["insights"] = build_insights(stats)
    return stats


def meta_payload(data_path):
    """Room list plus the earliest/latest booking dates (for the filters)."""
    rooms, bookings = load_records(data_path)
    dates = [d for d in (booking_date(b) for b in bookings) if d]
    return {
        "rooms": [str(r.get("name")) for r in rooms],
        "min_date": min(dates).isoformat() if dates else None,
        "max_date": max(dates).isoformat() if dates else None,
    }


def make_handler(data_path, page_html):
    """Build a request handler bound to one data file (127.0.0.1 only)."""

    class Handler(BaseHTTPRequestHandler):
        server_version = "RoomDashboard/1.0"

        def _send(self, code, body, ctype):
            raw = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _json(self, code, obj):
            self._send(code, json.dumps(obj), "application/json")

        def do_GET(self):
            parsed = urlparse(self.path)
            try:
                if parsed.path in ("/", "/index.html"):
                    self._send(200, page_html, "text/html")
                elif parsed.path == "/api/meta":
                    self._json(200, meta_payload(data_path))
                elif parsed.path == "/api/stats":
                    self._json(200, stats_payload(data_path,
                                                  parse_qs(parsed.query)))
                else:
                    self._json(404, {"error": "Not found: %s" % parsed.path})
            except ValueError as exc:
                # Bad user input (dates, range) -> clean 400, never a traceback.
                self._json(400, {"error": str(exc)})
            except engine.BookingError as exc:
                self._json(500, {"error": "Data file problem: %s" % exc})
            except Exception as exc:  # defensive: keep the server alive
                self._json(500, {"error": "Unexpected error: %s" % exc})

        def log_message(self, fmt, *args):
            sys.stderr.write("[dashboard] %s\n" % (fmt % args))

    return Handler


def main(argv=None):
    """Start the local dashboard server. Returns a process exit code."""
    parser = argparse.ArgumentParser(
        description="Local read-only dashboard for the meeting-room booking system.")
    parser.add_argument("--data", metavar="PATH", default=None,
                        help="JSON data file (default: same default as "
                             "booking_system.py, i.e. bookings.json next to it)")
    parser.add_argument("--port", type=int, default=8765, metavar="PORT",
                        help="port to listen on (default 8765)")
    args = parser.parse_args(argv)

    data_path = engine.resolve_data_path(args.data)
    try:
        engine.load_store(data_path)  # ensures the file exists
    except engine.BookingError as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 1
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port),
                                     make_handler(data_path, build_page()))
    except OSError as exc:
        print("ERROR: cannot bind 127.0.0.1:%d (%s). Try another --port."
              % (args.port, exc), file=sys.stderr)
        return 1

    print("Meeting room dashboard running at http://127.0.0.1:%d/"
          % server.server_address[1])
    print("Data file: %s" % data_path)
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
