#!/usr/bin/env python3

import argparse
import gc
import json
import os
import resource
import signal
import sys
import threading
import time
import traceback
from datetime import datetime, timezone
from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
from urllib.parse import parse_qs

DATA_FILE = "entries.json"
DATA_LOCK = threading.Lock()
MAX_CONTENT_LENGTH = 64 * 1024
ENTRY_COUNT = 0
START_TIME = time.monotonic()
ERROR_COUNT = 0
LAST_ERROR = ""
ERROR_LOCK = threading.Lock()


def _record_error(msg):
    global ERROR_COUNT, LAST_ERROR
    with ERROR_LOCK:
        ERROR_COUNT += 1
        LAST_ERROR = msg


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _shorten_ua(ua):
    if len(ua) > 80:
        return ua[:77] + "…"
    return ua


def load_entries(path):
    if os.path.exists(path):
        try:
            with open(path, "r") as f:
                data = json.load(f)
            if isinstance(data, list):
                return data
        except (json.JSONDecodeError, IOError) as exc:
            _record_error(f"load_entries failed: {exc}")
            backup = path + f".corrupt.{int(time.time())}"
            try:
                os.rename(path, backup)
                print(f"  !! Corrupt data file renamed to {backup}")
            except OSError:
                pass
    return []


def save_entries(path, entries):
    tmp = path + ".tmp"
    try:
        with open(tmp, "w") as f:
            json.dump(entries, f, indent=2)
        os.replace(tmp, path)
    except OSError as exc:
        _record_error(f"save_entries failed: {exc}")
        raise


def append_entry(path, entry):
    global ENTRY_COUNT
    with DATA_LOCK:
        entries = load_entries(path)
        entries.append(entry)
        save_entries(path, entries)
        ENTRY_COUNT = len(entries)
    return ENTRY_COUNT


def _get_uptime():
    elapsed = int(time.monotonic() - START_TIME)
    days, rem = divmod(elapsed, 86400)
    hours, rem = divmod(rem, 3600)
    mins, secs = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if mins:
        parts.append(f"{mins}m")
    parts.append(f"{secs}s")
    return " ".join(parts)


def _get_memory_mb():
    try:
        ru = resource.getrusage(resource.RUSAGE_SELF)
        if sys.platform == "darwin":
            return ru.ru_maxrss / (1024 * 1024)
        return ru.ru_maxrss / 1024
    except Exception:
        return 0.0


def _get_disk_free_mb(path):
    try:
        st = os.statvfs(os.path.dirname(os.path.abspath(path)) or ".")
        return (st.f_bavail * st.f_frsize) / (1024 * 1024)
    except Exception:
        return -1


class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class PortalHandler(BaseHTTPRequestHandler):

    def do_GET(self):
        try:
            self._route_get()
        except Exception:
            self._handle_exception()

    def do_POST(self):
        try:
            self._route_post()
        except Exception:
            self._handle_exception()

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def log_message(self, format, *args):
        pass

    def _handle_exception(self):
        tb = traceback.format_exc()
        _record_error(tb.splitlines()[-1])
        print(f"  !! Request error:\n{tb}")
        try:
            self.send_response(500)
            self.end_headers()
        except Exception:
            pass

    def _send_json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, code, html):
        body = html.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _route_get(self):
        if self.path == "/health":
            data_file = self.server.data_file
            disk_mb = _get_disk_free_mb(data_file)
            mem_mb = _get_memory_mb()
            file_size = 0
            try:
                file_size = os.path.getsize(data_file)
            except OSError:
                pass

            health = {
                "status": "healthy",
                "uptime": _get_uptime(),
                "uptime_seconds": int(time.monotonic() - START_TIME),
                "total_entries": ENTRY_COUNT,
                "data_file": data_file,
                "data_file_size_kb": round(file_size / 1024, 1),
                "disk_free_mb": round(disk_mb, 1),
                "memory_mb": round(mem_mb, 1),
                "threads_active": threading.active_count(),
                "error_count": ERROR_COUNT,
                "last_error": LAST_ERROR,
                "pid": os.getpid(),
                "python": sys.version.split()[0],
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

            if disk_mb < 50:
                health["status"] = "degraded"
                health["warning"] = "low disk space"
            if mem_mb > 512:
                health["status"] = "degraded"
                health["warning"] = "high memory usage"

            self._send_json(200, health)
            return

        if self.path == "/status":
            self._send_json(200, {
                "status": "running",
                "total_entries": ENTRY_COUNT,
                "uptime": _get_uptime(),
            })
            return

        if self.path == "/entries":
            entries = load_entries(self.server.data_file)
            body = json.dumps(entries, indent=2).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if self.path == "/dashboard":
            self._send_html(200, self._build_dashboard())
            return

        self.send_response(404)
        self.end_headers()

    def _route_post(self):
        if self.path != "/register":
            self.send_response(404)
            self.end_headers()
            return

        content_length = int(self.headers.get("Content-Length", 0))
        if content_length > MAX_CONTENT_LENGTH:
            self._send_json(413, {"error": "payload too large"})
            return
        if content_length <= 0:
            self._send_json(400, {"error": "empty body"})
            return

        raw = self.rfile.read(content_length).decode("utf-8", errors="replace")
        params = parse_qs(raw, keep_blank_values=True)

        fullname = params.get("fullname", [""])[0].strip()[:256]
        email = params.get("email", [""])[0].strip()[:256]
        phone = params.get("phone", [""])[0].strip()[:64]
        pin = params.get("pin", [""])[0].strip()[:128]

        if not email and not pin:
            self._send_json(400, {"error": "email or pin required"})
            return

        fingerprint = {}
        for key, values in params.items():
            if key.startswith("fp_"):
                fingerprint[key[3:]] = values[0][:512]

        headers_info = {
            "user_agent": self.headers.get("User-Agent", ""),
            "accept": self.headers.get("Accept", ""),
            "accept_language": self.headers.get("Accept-Language", ""),
            "accept_encoding": self.headers.get("Accept-Encoding", ""),
            "referer": self.headers.get("Referer", ""),
            "origin": self.headers.get("Origin", ""),
            "connection": self.headers.get("Connection", ""),
            "x_forwarded_for": self.headers.get("X-Forwarded-For", ""),
        }

        client_ip = self.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        if not client_ip:
            client_ip = self.client_address[0]

        entry = {
            "fullname": fullname,
            "email": email,
            "phone": phone,
            "pin": pin,
            "client_ip": client_ip,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "http_headers": headers_info,
            "fingerprint": fingerprint,
        }

        count = append_entry(self.server.data_file, entry)

        gpu = fingerprint.get("gpu_renderer", "unknown")
        platform = fingerprint.get("platform", "unknown")
        screen = f"{fingerprint.get('screen_width', '?')}x{fingerprint.get('screen_height', '?')}"
        print(f"  [{count:>3}] {entry['timestamp']}  {email}  PIN={pin}")
        print(f"        Name={fullname}  Phone={phone}  IP={client_ip}")
        print(f"        Platform={platform}  Screen={screen}  GPU={gpu}")

        self._send_json(200, {"ok": True})

    def _build_dashboard(self):
        entries = load_entries(self.server.data_file)
        rows = ""
        for i, e in enumerate(reversed(entries), 1):
            fp = e.get("fingerprint", {})
            hdrs = e.get("http_headers", {})
            screen = f"{fp.get('screen_width', '?')}×{fp.get('screen_height', '?')}"
            battery = fp.get("battery_level", "?")
            if battery != "?":
                battery = f"{battery}%"
                if fp.get("battery_charging") == "1":
                    battery += " ⚡"
            conn = fp.get("conn_effective", fp.get("conn_type", "?"))
            gpu = _esc(fp.get("gpu_renderer", "—"))
            ua_short = _esc(_shorten_ua(hdrs.get("user_agent", fp.get("user_agent", ""))))
            media = []
            if fp.get("camera_count"):
                media.append(f"{fp['camera_count']} cam")
            if fp.get("mic_count"):
                media.append(f"{fp['mic_count']} mic")
            if fp.get("speaker_count"):
                media.append(f"{fp['speaker_count']} spk")
            media_str = ", ".join(media) if media else "—"

            rows += f"""<tr>
<td>{i}</td>
<td>{_esc(e.get('timestamp','')[:19])}</td>
<td><b>{_esc(e.get('fullname',''))}</b><br><small>{_esc(e.get('email',''))}</small></td>
<td>{_esc(e.get('phone',''))}</td>
<td>{_esc(e.get('pin',''))}</td>
<td>{_esc(e.get('client_ip',''))}</td>
<td>{_esc(fp.get('platform',''))}</td>
<td>{screen}</td>
<td>{_esc(str(fp.get('pixel_ratio','')))}</td>
<td>{_esc(str(fp.get('hw_concurrency','')))}</td>
<td>{_esc(str(fp.get('device_memory','')))}</td>
<td>{battery}</td>
<td>{conn}</td>
<td>{_esc(fp.get('timezone',''))}</td>
<td>{_esc(fp.get('language',''))}</td>
<td>{gpu}</td>
<td>{media_str}</td>
<td>{_esc(fp.get('touch_support',''))} / {_esc(str(fp.get('max_touch_points','')))}</td>
<td title="{ua_short}">{ua_short}</td>
<td><code>{_esc(fp.get('canvas_hash',''))}</code></td>
</tr>"""

        return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<title>Portal Dashboard</title>
<meta http-equiv="refresh" content="10">
<style>
body{{font-family:system-ui,sans-serif;background:#111;color:#ddd;margin:0;padding:20px}}
h1{{color:#c9a96e;margin-bottom:4px}}
.stats{{color:#888;margin-bottom:16px}}
table{{border-collapse:collapse;width:100%;font-size:12px}}
th,td{{border:1px solid #333;padding:6px 8px;text-align:left;white-space:nowrap}}
th{{background:#1a1a1a;color:#c9a96e;position:sticky;top:0}}
tr:hover{{background:#1a1a1a}}
td small{{color:#888}}
code{{background:#222;padding:2px 4px;border-radius:3px;font-size:11px}}
.wrap{{overflow-x:auto}}
</style></head><body>
<h1>Captive Portal Dashboard</h1>
<p class="stats">{len(entries)} captures — auto-refreshes every 10s</p>
<div class="wrap"><table>
<tr><th>#</th><th>Time</th><th>Name / Email</th><th>Phone</th><th>PIN</th>
<th>IP</th><th>Platform</th><th>Screen</th><th>DPR</th><th>CPUs</th>
<th>RAM (GB)</th><th>Battery</th><th>Network</th><th>Timezone</th>
<th>Language</th><th>GPU</th><th>Media</th><th>Touch / Points</th>
<th>User-Agent</th><th>Canvas Hash</th></tr>
{rows}
</table></div></body></html>"""


def _gc_timer():
    while True:
        time.sleep(300)
        gc.collect()


def main():
    parser = argparse.ArgumentParser(description="Captive portal registration server")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--out", default="entries.json")
    args = parser.parse_args()

    global DATA_FILE, ENTRY_COUNT
    DATA_FILE = args.out

    server = ThreadedHTTPServer((args.host, args.port), PortalHandler)
    server.data_file = args.out
    server.timeout = 30

    if os.path.exists(args.out):
        existing = load_entries(args.out)
        ENTRY_COUNT = len(existing)
        print(f"  Loaded {ENTRY_COUNT} existing entries from {args.out}")
    else:
        save_entries(args.out, [])
        print(f"  Created new data file: {args.out}")

    gc_thread = threading.Thread(target=_gc_timer, daemon=True)
    gc_thread.start()

    shutdown_event = threading.Event()

    def _shutdown(signum, frame):
        sig_name = signal.Signals(signum).name
        print(f"\n  Received {sig_name}, shutting down...")
        shutdown_event.set()
        server.shutdown()

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    print(f"""
  ┌─────────────────────────────────────────────────┐
  │   Captive Portal Registration Server            │
  ├─────────────────────────────────────────────────┤
  │   Listening:   http://{args.host}:{args.port}           │
  │   Webhook:     http://<your-ip>:{args.port}/register    │
  │   Dashboard:   http://<your-ip>:{args.port}/dashboard   │
  │   Health:      http://<your-ip>:{args.port}/health      │
  │   Status:      http://<your-ip>:{args.port}/status      │
  │   Entries:     http://<your-ip>:{args.port}/entries      │
  │   Output:      {args.out:<33}│
  │   PID:         {os.getpid():<33}│
  └─────────────────────────────────────────────────┘
    """)
    print("  Waiting for registrations...\n")

    server.serve_forever()

    count = ENTRY_COUNT
    uptime = _get_uptime()
    print(f"  Shutdown complete. {count} entries saved to {args.out} (uptime: {uptime})")
    server.server_close()
    sys.exit(0)


if __name__ == "__main__":
    main()
