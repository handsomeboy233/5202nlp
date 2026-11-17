#!/usr/bin/env python3
"""dashboard.py - usage dashboard for the meeting room booking system.

Reads the SAME SQLite records written by meeting_room_booking.py and shows, for a
chosen date range: per-room booking counts, total reserved time and utilisation,
the busiest days and times, and cancellation counts, with clear charts/summary.

Modes:
  * CLI report:        python3 dashboard.py --from 2030-06-01 --to 2030-06-30
  * Interactive web:   python3 dashboard.py --serve [--port 8000]
    then open http://127.0.0.1:8000/ and pick a date range in the form.

STATS CONVENTIONS:
  * Usage (counts, reserved minutes, busyness) uses status='confirmed' only.
  * Cancelled bookings are counted separately and add NO reserved time.
  * Cancellation rate = cancelled / (confirmed + cancelled) in the range.
  * Busiest times = RESERVED MINUTES summed per clock hour (a 08:00-10:00
    booking adds 60 min to hour 08 and 60 min to hour 09), not start counts.
  * Per-room utilisation denominator = 720 min x days (ONE room's hours).
  * Overall utilisation denominator = 720 min x days x number of rooms.
  * Empty data is shown honestly as 0 / '--', never faked.
"""
import argparse
import sys
import urllib.parse
from datetime import date as _date, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

from meeting_room_booking import (
    connect, parse_date, parse_time, fmt_time, DAY_START, DAY_END)

WORKDAY_MIN = DAY_END - DAY_START  # 720


def daterange(d1, d2):
    d = d1
    while d <= d2:
        yield d.isoformat()
        d += timedelta(days=1)


def fetch(con, d1, d2):
    """Return (rooms, rows) for bookings dated within [d1, d2] (ISO strings)."""
    rooms = con.execute(
        "SELECT id, name, capacity, location FROM rooms ORDER BY name").fetchall()
    rows = con.execute(
        "SELECT b.id, r.name, b.date, b.start, b.end, b.booker, b.title, b.status "
        "FROM bookings b JOIN rooms r ON r.id = b.room_id "
        "WHERE b.date >= ? AND b.date <= ? ORDER BY b.date, b.start",
        (d1, d2)).fetchall()
    return rooms, rows


def hour_minutes(s, e):
    """Split reserved minutes in [s,e) (minutes since midnight) per clock hour."""
    out = {}
    h = s // 60
    cur = s
    while cur < e:
        nxt = min((h + 1) * 60, e)
        out[h] = out.get(h, 0) + (nxt - cur)
        cur = nxt
        h += 1
    return out


def analyse(rooms, rows, days):
    """Aggregate rows. per_room util uses that room's own hours (720*days);
    overall util uses 720*days*rooms. per_hour stores reserved MINUTES."""
    per_room = {name: {"confirmed": 0, "minutes": 0, "cancelled": 0}
                for _, name, _, _ in rooms}
    per_day, per_hour = {}, {}
    tot_c = tot_min = tot_x = 0
    for _bid, name, d, st, en, _by, _title, status in rows:
        rec = per_room.setdefault(name, {"confirmed": 0, "minutes": 0,
                                         "cancelled": 0})
        if status == "cancelled":
            rec["cancelled"] += 1
            tot_x += 1
            continue
        s, e = parse_time(st), parse_time(en)
        mins = e - s
        rec["confirmed"] += 1
        rec["minutes"] += mins
        per_day[d] = per_day.get(d, 0) + 1
        for h, m in hour_minutes(s, e).items():
            per_hour[h] = per_hour.get(h, 0) + m
        tot_c += 1
        tot_min += mins
    room_denom = WORKDAY_MIN * max(days, 1)
    overall_denom = room_denom * max(len(rooms), 1)
    for rec in per_room.values():
        rec["util"] = rec["minutes"] / room_denom * 100 if room_denom else 0.0
    return {
        "per_room": per_room, "per_day": per_day, "per_hour": per_hour,
        "confirmed": tot_c, "minutes": tot_min, "cancelled": tot_x,
        "room_denom": room_denom, "denom": overall_denom,
        "rate": (tot_x / (tot_c + tot_x) * 100) if (tot_c + tot_x) else 0.0,
        "util": (tot_min / overall_denom * 100) if overall_denom else 0.0,
    }


def bar(value, vmax, width=24):
    if vmax <= 0:
        return ""
    n = int(round(value / vmax * width))
    return "#" * n if value > 0 else ""


def hhmm(hour):
    return "%02d:00-%02d:00" % (hour, hour + 1)


def render(rooms, stats, d1, d2, days):
    print("=" * 64)
    print("ROOM USAGE DASHBOARD  %s .. %s  (%d day%s)"
          % (d1, d2, days, "" if days == 1 else "s"))
    print("=" * 64)
    if not rooms:
        print("No rooms defined. Run: python3 meeting_room_booking.py init --seed")
        return
    pr = stats["per_room"]
    print("\nPer-room usage (confirmed only; per-room capacity %dm/day)"
          % WORKDAY_MIN)
    print("  %-12s %7s %10s %8s %10s" % ("room", "booked", "reserved",
                                         "util%", "cancelled"))
    mx = max([v["confirmed"] for v in pr.values()] + [0])
    for name in sorted(pr):
        v = pr[name]
        print("  %-12s %7d %8dm %7.1f%% %10d  %s"
              % (name, v["confirmed"], v["minutes"], v["util"],
                 v["cancelled"], bar(v["confirmed"], mx)))
    print("\nBusiest days (confirmed bookings)")
    if not stats["per_day"]:
        print("  -- no confirmed bookings in range --")
    else:
        mxd = max(stats["per_day"].values())
        for d in sorted(stats["per_day"]):
            print("  %s  %3d  %s" % (d, stats["per_day"][d],
                                     bar(stats["per_day"][d], mxd)))
    print("\nBusiest hours (reserved minutes per clock hour)")
    if not stats["per_hour"]:
        print("  -- no confirmed bookings in range --")
    else:
        mxh = max(stats["per_hour"].values())
        for h in sorted(stats["per_hour"]):
            print("  %s %5dm  %s" % (hhmm(h), stats["per_hour"][h],
                                     bar(stats["per_hour"][h], mxh)))
    print("\nCancellations")
    print("  cancelled bookings: %d   cancellation rate: %.1f%%"
          % (stats["cancelled"], stats["rate"]))
    for name in sorted(pr):
        if pr[name]["cancelled"]:
            print("  %-12s %d cancelled" % (name, pr[name]["cancelled"]))


def summary_lines(stats):
    out = []
    out.append("confirmed bookings: %d   reserved: %dh %dm   overall usage: %s"
               % (stats["confirmed"], stats["minutes"] // 60,
                  stats["minutes"] % 60,
                  "--" if stats["confirmed"] == 0
                  else "%.1f%% of working hours" % stats["util"]))
    out.append("cancelled bookings: %d   cancellation rate: %.1f%%"
               % (stats["cancelled"], stats["rate"]))
    if stats["confirmed"] == 0 and stats["cancelled"] == 0:
        out.append("No bookings recorded in this range - nothing to compare yet.")
        return out
    util = {n: v["util"] for n, v in stats["per_room"].items()}
    if util:
        busiest = max(util, key=util.get)
        quietest = min(util, key=util.get)
        out.append("busiest room:  %s (%.1f%% used)" % (busiest, util[busiest]))
        out.append("quietest room: %s (%.1f%% used)" % (quietest, util[quietest]))
        heavy = sorted(n for n, u in util.items() if u >= 60)
        light = sorted(n for n, u in util.items() if u <= 20)
        if heavy:
            out.append("heavily used (>=60%): " + ", ".join(heavy))
        if light:
            out.append("underused (<=20%):    " + ", ".join(light))
        if heavy and light and busiest != quietest:
            out.append("hint: consider shifting room capacity away from an "
                       "underused room towards '%s'." % busiest)
    return out


def summary(stats, days):
    print("\nSummary & allocation hint")
    for line in summary_lines(stats):
        print("  " + line)


def resolve_range(frm, to):
    d1 = parse_date(frm) if frm else None
    d2 = parse_date(to) if to else None
    if frm and d1 is None:
        return None, None, "invalid --from '%s' (expected YYYY-MM-DD)" % frm
    if to and d2 is None:
        return None, None, "invalid --to '%s' (expected YYYY-MM-DD)" % to
    if d1 is None:
        d1 = _date.today()
    if d2 is None:
        d2 = d1 + timedelta(days=29)
    if d2 < d1:
        return None, None, "--to (%s) is before --from (%s)" % (d2, d1)
    return d1, d2, (d2 - d1).days + 1


def cmd_dashboard(con, a):
    d1, d2, days = resolve_range(a.frm, a.to)
    if d1 is None:
        print("ERROR: " + days)
        return 1
    rooms, rows = fetch(con, d1.isoformat(), d2.isoformat())
    stats = analyse(rooms, rows, days)
    render(rooms, stats, d1.isoformat(), d2.isoformat(), days)
    summary(stats, days)
    return 0


def _h(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def bars_html(items, unit=""):
    if not items:
        return "<p class='empty'>-- no confirmed bookings in range --</p>"
    vmax = max(v for _, v in items) or 1
    rows = []
    for label, v in items:
        w = int(round(v / vmax * 100))
        rows.append(
            "<div class='row'><span class='lbl'>%s</span>"
            "<span class='bar'><i style='width:%d%%'></i></span>"
            "<span class='val'>%d%s</span></div>" % (_h(label), w, v, unit))
    return "".join(rows)


def page_html(rooms, stats, frm, to, days):
    per = stats["per_room"]
    room_items = [(n, per[n]["confirmed"]) for n in sorted(per)]
    day_items = [(d, stats["per_day"][d]) for d in sorted(stats["per_day"])]
    hour_items = [(hhmm(h), stats["per_hour"][h])
                  for h in sorted(stats["per_hour"])]
    room_rows = []
    for n in sorted(per):
        v = per[n]
        room_rows.append(
            "<tr><td>%s</td><td>%d</td><td>%dh %dm</td><td>%.1f%%</td>"
            "<td>%d</td></tr>"
            % (_h(n), v["confirmed"], v["minutes"] // 60, v["minutes"] % 60,
               v["util"], v["cancelled"]))
    if not room_rows:
        room_rows.append("<tr><td colspan=5 class='empty'>no rooms defined</td></tr>")
    summ = "".join("<li>%s</li>" % _h(l) for l in summary_lines(stats))
    note = ("Showing %s .. %s (%d days). Usage = confirmed bookings only; "
            "cancelled counted separately. Per-room %% is reserved minutes / "
            "(%dm x %d days). Busiest hours use reserved minutes."
            % (frm, to, days, WORKDAY_MIN, days))
    return """<!doctype html><html><head><meta charset="utf-8">
<title>Room usage dashboard</title><style>
 body{{font-family:system-ui,Arial,sans-serif;margin:24px;color:#222}}
 h1{{font-size:20px}} h2{{font-size:16px;margin-top:24px}}
 form{{background:#f4f4f8;padding:12px;border-radius:8px;display:inline-block}}
 input{{padding:4px}} button{{padding:5px 12px}}
 table{{border-collapse:collapse;margin-top:8px}}
 th,td{{border:1px solid #ccc;padding:4px 10px;text-align:left}}
 .row{{display:flex;align-items:center;gap:8px;margin:3px 0}}
 .lbl{{width:150px}} .val{{width:80px;text-align:right}}
 .bar{{background:#e6e6ee;width:260px;height:14px;display:inline-block;border-radius:3px}}
 .bar i{{display:block;height:14px;background:#4a76c8;border-radius:3px}}
 .empty{{color:#888}} .note{{color:#555;font-size:13px}}
</style></head><body>
<h1>Meeting room usage dashboard</h1>
<form method="get" action="/">
 <label>from <input type="date" name="from" value="{frm}"></label>
 <label>to <input type="date" name="to" value="{to}"></label>
 <button type="submit">Update</button>
</form>
<p class="note">{note}</p>
<h2>Per-room usage</h2>
<table><tr><th>room</th><th>booked</th><th>reserved</th><th>util</th>
<th>cancelled</th></tr>{rows}</table>
<h2>Bookings per room</h2>{rbar}
<h2>Busiest days</h2>{dbar}
<h2>Busiest hours (reserved minutes)</h2>{hbar}
<h2>Summary &amp; allocation hint</h2><ul>{summ}</ul>
</body></html>""".format(
        frm=_h(frm), to=_h(to), note=_h(note),
        rows="".join(room_rows), rbar=bars_html(room_items),
        dbar=bars_html(day_items), hbar=bars_html(hour_items, "m"), summ=summ)


def _handler_factory(con_factory):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(u.query)
            frm = q.get("from", [""])[0]
            to = q.get("to", [""])[0]
            d1, d2, days = resolve_range(frm, to)
            if d1 is None:
                status = 400
                body = ("<!doctype html><html><head><meta charset='utf-8'>"
                        "<title>Invalid date range</title></head><body>"
                        "<h1>Invalid date range</h1><p>ERROR: %s</p>"
                        "<p><a href='/'>Back to dashboard</a></p>"
                        "</body></html>" % _h(days)).encode("utf-8")
            else:
                status = 200
                con = con_factory()
                try:
                    rooms, rows = fetch(con, d1.isoformat(), d2.isoformat())
                    stats = analyse(rooms, rows, days)
                    body = page_html(rooms, stats, d1.isoformat(),
                                     d2.isoformat(), days).encode("utf-8")
                finally:
                    con.close()
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    return H


def run_server(port):
    con = connect()
    n = con.execute("SELECT COUNT(*) FROM rooms").fetchone()[0]
    con.close()
    srv = HTTPServer(("127.0.0.1", port), _handler_factory(connect))
    print("Dashboard on http://127.0.0.1:%d/  (Ctrl-C to stop; %d rooms)"
          % (port, n))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="dashboard.py",
        description="Usage dashboard for the meeting room booking system.")
    p.add_argument("--from", dest="frm", help="start date YYYY-MM-DD")
    p.add_argument("--to", dest="to", help="end date YYYY-MM-DD (inclusive)")
    p.add_argument("--serve", action="store_true",
                   help="run the interactive web dashboard instead of a report")
    p.add_argument("--port", type=int, default=8000, help="web port (default 8000)")
    a = p.parse_args(argv)
    if a.serve:
        return run_server(a.port)
    con = connect()
    try:
        return cmd_dashboard(con, a)
    finally:
        con.close()


if __name__ == "__main__":
    sys.exit(main())
