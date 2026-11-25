"""Local read-only dashboard server for the meeting room booking system.

The HTML/CSS/JS lives in ``bookings/page*.txt`` next to this module and is read
at request time, so the page has no Python string delimiters and can be edited
like any other asset.  Standard library only; binds to 127.0.0.1 only.

    python3 -m bookings.server --db bookings.sqlite3 [--port 8000] [--no-browser]
    python3 -m bookings dashboard --port 8000
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import DEFAULT_DB, BookingError

HOST = "127.0.0.1"
PAGE_FILES = ("page.txt", "page_js.txt", "page_js2.txt", "page_js3.txt")


def page_html() -> bytes:
    """Assemble the single-page UI from its text parts (cached per call)."""
    base = Path(__file__).resolve().parent
    chunks = []
    for name in PAGE_FILES:
        chunks.append((base / name).read_text(encoding="utf-8"))
    return "".join(chunks).encode("utf-8")


def _payload_for(db_path: str, query: dict) -> dict:
    """Build the analytics payload for the query string of /api/summary."""
    from . import dashboard as D

    start = (query.get("start") or [None])[0] or None
    end = (query.get("end") or [None])[0] or None
    rooms = [r for r in query.get("room", []) if r and r.strip()] or None
    return D.build(db_path, start=start, end=end, rooms=rooms)


def make_handler(db_path: str):
    class Handler(BaseHTTPRequestHandler):
        server_version = "BookingsDashboard/1.0"

        def log_message(self, fmt, *args):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

        def _send(self, code: int, body: bytes, ctype: str):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, code: int, obj: dict):
            self._send(code, json.dumps(obj).encode("utf-8"),
                       "application/json; charset=utf-8")

        def do_GET(self):  # noqa: N802 - required name
            parsed = urlparse(self.path)
            route = parsed.path.rstrip("/") or "/"
            try:
                if route == "/":
                    return self._send(200, page_html(), "text/html; charset=utf-8")
                if route == "/health":
                    return self._json(200, {"ok": True})
                if route == "/api/summary":
                    query = parse_qs(parsed.query, keep_blank_values=False)
                    try:
                        payload = _payload_for(db_path, query)
                    except BookingError as exc:
                        return self._json(400, {"error": str(exc)})
                    return self._send(200, json.dumps(payload).encode("utf-8"),
                                      "application/json; charset=utf-8")
                return self._json(404, {"error": "not found"})
            except Exception as exc:  # never leak internals to the client
                traceback.print_exc(file=sys.stderr)
                return self._json(500, {"error": "internal error: %s" % type(exc).__name__})

    return Handler


def make_server(db_path: str = DEFAULT_DB, host: str = HOST, port: int = 8000,
                bind_and_activate: bool = True) -> ThreadingHTTPServer:
    """Create (but do not start) a dashboard server bound to loopback only."""
    if host != HOST:
        raise ValueError("dashboard binds to 127.0.0.1 only")
    httpd = ThreadingHTTPServer((host, port), make_handler(db_path),
                               bind_and_activate=bind_and_activate)
    httpd.daemon_threads = True
    return httpd


def _serve(db_path: str, port: int, open_browser: bool) -> int:
    httpd = None
    last_error = None
    for candidate in range(port, port + 11):
        try:
            httpd = make_server(db_path, HOST, candidate)
            break
        except OSError as exc:
            last_error = exc
    if httpd is None:
        print("error: no free port in %d-%d (%s)" % (port, port + 10, last_error),
              file=sys.stderr)
        return 1

    url = "http://127.0.0.1:%d/" % httpd.server_address[1]
    print("Dashboard: %s" % url, flush=True)
    print("Serving %s (Ctrl-C to stop)" % db_path, flush=True)
    if open_browser and not os.environ.get("BOOKINGS_NO_BROWSER"):
        try:
            webbrowser.open(url)
        except Exception:  # browser support is optional
            pass
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nDashboard stopped.", flush=True)
    finally:
        httpd.server_close()
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        prog="bookings.server",
        description="Serve the room-usage dashboard on http://127.0.0.1.")
    p.add_argument("--db", default=DEFAULT_DB, help="database file (default: %(default)s)")
    p.add_argument("--port", type=int, default=8000,
                   help="port to bind (default 8000; tries up to 8010 if busy)")
    p.add_argument("--no-browser", action="store_true", help="do not open a browser")
    args = p.parse_args(argv)
    return _serve(args.db, args.port, not args.no_browser)


if __name__ == "__main__":
    raise SystemExit(main())
