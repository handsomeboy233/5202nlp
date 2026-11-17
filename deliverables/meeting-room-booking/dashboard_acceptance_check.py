"""Run in Docker with this directory mounted read-only at /workspace."""
import importlib
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

sys.dont_write_bytecode = True
passed = []
server = None


def cli(*args):
    p = subprocess.run([sys.executable, 'meeting_room_booking.py', *args],
                       capture_output=True, text=True, timeout=5)
    assert p.returncode == 0, (args, p.stdout, p.stderr)


def get(query):
    try:
        with urllib.request.urlopen(base + query, timeout=2) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


try:
    with tempfile.TemporaryDirectory() as tmp:
        for name in ('meeting_room_booking.py', 'dashboard.py'):
            shutil.copy(Path('/workspace') / name, tmp)
        os.chdir(tmp)
        sys.path.insert(0, tmp)
        cli('init')
        for room in ('Alpha', 'Beta'):
            cli('rooms', 'add', '--name', room, '--capacity', '8', '--location', 'Test')
        fixtures = [('Alpha', '2030-06-01', '08:00', '10:00'),
                    ('Alpha', '2030-06-02', '09:00', '10:00'),
                    ('Beta', '2030-06-01', '09:00', '10:00'),
                    ('Beta', '2030-06-01', '11:00', '12:00')]
        for room, day, start, end in fixtures:
            cli('book', '--room', room, '--date', day, '--start', start,
                '--end', end, '--by', 'reviewer', '--title', 'Fixture')
        with sqlite3.connect('bookings.db') as con:
            cancelled_id = con.execute("SELECT id FROM bookings WHERE start='09:00' AND date='2030-06-01'").fetchone()[0]
            refresh_id = con.execute("SELECT id FROM bookings WHERE date='2030-06-02'").fetchone()[0]
        cli('cancel', '--id', str(cancelled_id))
        d = importlib.import_module('dashboard')

        def stats(start, end, days):
            con = d.connect()
            try:
                return d.analyse(*d.fetch(con, start, end), days)
            finally:
                con.close()

        s = stats('2030-06-01', '2030-06-02', 2)
        assert (s['confirmed'], s['minutes'], s['cancelled'], s['rate']) == (3, 240, 1, 25)
        assert s['room_denom'] == 1440 and s['denom'] == 2880
        assert abs(s['util'] - 240 / 2880 * 100) < 1e-8
        assert s['per_room']['Alpha']['util'] == 12.5
        assert abs(s['per_room']['Beta']['util'] - 60 / 1440 * 100) < 1e-8
        assert s['per_day'] == {'2030-06-01': 2, '2030-06-02': 1}
        assert s['per_hour'] == {8: 60, 9: 120, 11: 60}
        passed.append('actual_records_counts_minutes_utilisation_cancellations_and_busy_periods')
        s = stats('2030-06-02', '2030-06-02', 1)
        assert (s['confirmed'], s['minutes'], s['cancelled']) == (1, 60, 0)
        passed.append('date_filter_changes_actual_statistics')
        s = stats('2031-01-01', '2031-01-01', 1)
        assert (s['confirmed'], s['minutes'], s['cancelled'], s['rate']) == (0, 0, 0, 0)
        assert d.analyse([], [], 1)['confirmed'] == 0
        passed.append('empty_ranges_and_empty_rooms')
        assert d.hour_minutes(510, 630) == {8: 30, 9: 60, 10: 30}
        passed.append('partial_hour_occupation')
        assert d.resolve_range('2030-1-01', '2030-01-02')[0] is None
        assert d.resolve_range('2030-01-03', '2030-01-02')[0] is None
        passed.append('strict_and_reversed_date_validation')
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        base = f'http://127.0.0.1:{port}/'
        server = subprocess.Popen([sys.executable, 'dashboard.py', '--serve', '--port', str(port)],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for attempt in range(50):
            try:
                status, html = get('?from=2030-06-01&to=2030-06-02')
                break
            except urllib.error.URLError:
                assert server.poll() is None, 'server exited'
                time.sleep(0.05)
        else:
            raise AssertionError('server did not start')
        assert status == 200 and 'type="date"' in html and '<form' in html and 'class=' in html
        assert 'confirmed bookings: 3' in html and 'reserved: 4h 0m' in html
        assert 'cancellation rate: 25.0%' in html and 'Alpha' in html and 'Beta' in html
        passed.append('http_date_controls_charts_and_actual_summary')
        status, html = get('?from=2030-06-02&to=2030-06-02')
        assert status == 200 and 'confirmed bookings: 1' in html and 'cancellation rate: 0.0%' in html
        passed.append('http_selected_range_updates_summary')
        for query in ('?from=bad&to=2030-01-01', '?from=2030-01-03&to=2030-01-01'):
            status, html = get(query)
            assert status == 400 and 'ERROR' in html
        passed.append('http_bad_ranges_return_400')
        cli('cancel', '--id', str(refresh_id))
        status, html = get('?from=2030-06-01&to=2030-06-02')
        assert status == 200 and 'confirmed bookings: 2' in html and 'reserved: 3h 0m' in html
        assert 'cancellation rate: 50.0%' in html
        passed.append('http_refresh_reads_actual_cancellation')
    print(json.dumps({'ok': True, 'passed': passed, 'count': len(passed)}))
except Exception as e:
    print(json.dumps({'ok': False, 'passed': passed, 'error': f'{type(e).__name__}: {e}'}))
    sys.exit(1)
finally:
    if server is not None:
        server.terminate()
        server.wait(timeout=5)
