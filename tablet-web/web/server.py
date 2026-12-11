"""Tiny web server for the tablet display (Python standard library only).

GET  /               the page (static/index.html)
GET  /static/...     page files; static/art/ holds the scene art drawn by web/make_art.py
GET  /gui/...        gui/assets/ (cup and cat images, Be Vietnam Pro fonts), shared with the Qt GUI
GET  /menu.json      the drinks from gui/menu.py
GET  /events         Server-Sent Events: a full state snapshot first, then every change
POST /touch          any tap (keeps the screen awake 60 s, like the wake sensor)
POST /continue       Continue on the welcome screen
POST /order          {"index": n} -> {"accepted": bool}; the machine then asks for payment
POST /cancel         Cancel on the pay screen
POST /reset          staff Reset on the error screen
POST /sim/presence   {"close": bool}   only with --sim
POST /sim/tap        tap a card         only with --sim
"""
import json
import queue
import threading
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from gui.menu import MENU
from interfaces import Drink

STATIC_DIR = Path(__file__).resolve().parent / "static"
GUI_ASSETS_DIR = Path(__file__).resolve().parent.parent / "gui" / "assets"
KEEPALIVE_S = 15.0
# Fixed types: Windows' registry can map .js to text/plain, which browsers refuse to run.
TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css",
         ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png",
         ".ttf": "font/ttf", ".txt": "text/plain"}


class TabletServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, bridge, submit, cancel_payment, sim=None):
        """sim: the simulated range finder (hardware/sim.SimRange) in --sim, else None."""
        self.bridge = bridge
        self.submit = submit
        self.cancel_payment = cancel_payment
        self.sim = sim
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
    server_version = "TeaShop/2"

    def log_message(self, fmt, *args):
        pass   # keep the terminal quiet; errors still show via send_error

    # GET
    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            self._file(STATIC_DIR / "index.html")
        elif path.startswith("/static/"):
            self._from(STATIC_DIR, path[len("/static/"):])
        elif path.startswith("/gui/"):
            self._from(GUI_ASSETS_DIR, path[len("/gui/"):])
        elif path == "/menu.json":
            self._json([asdict(tea) for tea in MENU])
        elif path == "/events":
            self._events()
        else:
            self.send_error(404)

    def _from(self, root, rel):
        target = (root / rel).resolve()
        if root.resolve() not in target.parents or not target.is_file():
            self.send_error(404)
            return
        self._file(target)

    def _file(self, path):
        data = path.read_bytes()
        ctype = TYPES.get(path.suffix.lower(), "application/octet-stream")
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

    # POST
    def do_POST(self):
        path = self.path.split("?", 1)[0]
        body = self._body()
        if body is None:
            self._json({"error": "bad JSON"}, 400)
            return
        server = self.server
        bridge = server.bridge
        if path == "/touch":
            bridge.touch()
            self._json({"ok": True})
        elif path == "/continue":
            self._json({"ok": bridge.go_on()})
        elif path == "/order":
            index = body.get("index")
            if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(MENU):
                self._json({"accepted": False, "error": "bad index"}, 400)
                return
            self._json({"accepted": bridge.order(Drink(index, MENU[index].name), server.submit)})
        elif path == "/cancel":
            self._json({"ok": bridge.cancel(server.cancel_payment)})
        elif path == "/reset":
            bridge.reset()
            self._json({"ok": True})
        elif path == "/sim/presence" and server.sim is not None:
            server.sim.distance_m_value = 0.3 if body.get("close") else None
            self._json({"ok": True})
        elif path == "/sim/tap" and server.sim is not None:
            server.sim.tap()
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
