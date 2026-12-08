"""Tiny web server for the tablet display (Python standard library only).

GET  /             the page (static/index.html)
GET  /static/...   page files (js, css, optional art in static/assets/)
GET  /menu.json    the tea menu from menu.py
GET  /assets.json  which optional art files exist in static/assets/
GET  /events       Server-Sent Events: a full state snapshot first, then every change
POST /order        {"index": n} -> {"accepted": bool}
POST /reset        staff Reset on the error screen
POST /touch        a tap on the tablet (keeps it awake 60 s, like the wake sensor)
POST /sim/presence {"close": bool}   only with --sim
"""
import json
import mimetypes
import queue
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from interfaces import Drink
from menu import MENU, menu_json

STATIC_DIR = Path(__file__).resolve().parent / "static"
# Optional SpriteCook art in static/assets/. The page uses whichever exist, else draws its own.
ASSET_NAMES = ["backdrop.png", "lantern.png", "counter.png", "cup.png", "pearl.png",
               "brazier.png", "brazier_sheet.png", "brazier_sheet.json",
               "cat.png", "cat_sheet.png", "cat_sheet.json"]
KEEPALIVE_S = 15.0
# Fixed types: Windows' registry can map .js to text/plain, which browsers refuse to run.
TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css",
         ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png"}


class TabletServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, bridge, submit, set_presence=None):
        self.bridge = bridge
        self.submit = submit
        self.set_presence = set_presence   # only in --sim: callable(bool)
        self._thread = None
        super().__init__(address, Handler)

    def start(self):
        """Serve on a background thread. Returns the thread."""
        self._thread = threading.Thread(target=self.serve_forever, name="web-server", daemon=True)
        self._thread.start()
        return self._thread

    def stop(self):
        """Close open event streams, stop serving and free the port."""
        self.bridge.close()
        if self._thread is not None:
            self.shutdown()   # would wait forever if serve_forever never ran
            self._thread.join(timeout=2)
        self.server_close()


class Handler(BaseHTTPRequestHandler):
    server_version = "TeaShop/1"

    def log_message(self, fmt, *args):
        pass   # keep the terminal quiet; errors still show via send_error

    # ---- GET ------------------------------------------------------------------
    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            self._file(STATIC_DIR / "index.html")
        elif path.startswith("/static/"):
            self._static(path[len("/static/"):])
        elif path == "/menu.json":
            self._json(menu_json())
        elif path == "/assets.json":
            self._json([n for n in ASSET_NAMES if (STATIC_DIR / "assets" / n).is_file()])
        elif path == "/events":
            self._events()
        else:
            self.send_error(404)

    def _static(self, rel):
        target = (STATIC_DIR / rel).resolve()
        if STATIC_DIR not in target.parents or not target.is_file():
            self.send_error(404)
            return
        self._file(target)

    def _file(self, path):
        data = path.read_bytes()
        ctype = TYPES.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] \
            or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith(("javascript", "json")):
            ctype += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def _events(self):
        bridge = self.server.bridge
        q = bridge.subscribe()
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            self.wfile.write(b"retry: 2000\n\n")
            while True:
                try:
                    message = q.get(timeout=KEEPALIVE_S)
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")   # keeps Wi-Fi/browsers from timing out
                    self.wfile.flush()
                    continue
                if message is None:
                    return   # server shutting down
                self.wfile.write(f"data: {message}\n\n".encode("utf-8"))
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass   # the tablet went away; it reconnects by itself
        finally:
            bridge.unsubscribe(q)

    # ---- POST -----------------------------------------------------------------
    def do_POST(self):
        path = self.path.split("?", 1)[0]
        body = self._body()
        if body is None:
            self._json({"error": "bad JSON"}, 400)
            return
        bridge = self.server.bridge
        if path == "/order":
            index = body.get("index")
            if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(MENU):
                self._json({"accepted": False, "error": "bad index"}, 400)
                return
            accepted = bridge.order(Drink(index, MENU[index].name), self.server.submit)
            self._json({"accepted": accepted})
        elif path == "/reset":
            bridge.reset()
            self._json({"ok": True})
        elif path == "/touch":
            bridge.touch()
            self._json({"ok": True})
        elif path == "/sim/presence" and self.server.set_presence is not None:
            self.server.set_presence(bool(body.get("close")))
            self._json({"ok": True})
        else:
            self.send_error(404)

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length == 0:
            return {}
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None
        return body if isinstance(body, dict) else None

    def _json(self, data, status=200):
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(payload)
