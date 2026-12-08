"""Master controller with the TABLET display: the Pi serves the GUI as a web page.

Run on the Pi:       python3 main_web.py
Run anywhere (demo): python3 main_web.py --sim
Then open http://<pi-ip>:8000 on the tablet (http://localhost:8000/?debug=1 on a laptop).
Ctrl+C (or systemctl stop) shuts down and turns everything off.

Same machine wiring as main.py (it reuses main.py's build functions); only the display differs:
WebBridge + a small web server instead of the Qt window.
"""
import argparse
import sys
import threading

from main import build_real, build_sim, build_threads, install_signal_handlers, run_all, stop_threads
from web.server import TabletServer
from web.web_bridge import WebBridge


def main(argv=None):
    parser = argparse.ArgumentParser(description="Tea Shop master controller (tablet display)")
    parser.add_argument("--sim", action="store_true", help="run with simulated hardware")
    parser.add_argument("--host", default="0.0.0.0", help="address to listen on (default all)")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)

    quit_event = threading.Event()
    install_signal_handlers(quit_event.set)

    bridge = WebBridge(sim=args.sim)
    machine = build_sim(bridge) if args.sim else build_real(bridge)
    sequence_thread, threads = build_threads(machine, bridge)

    set_presence = None
    if args.sim:
        def set_presence(close):
            machine.presence.close = close

    server = None
    started = False
    try:
        server = TabletServer((args.host, args.port), bridge, sequence_thread.submit, set_presence)
        for thread in threads:
            thread.start()
        started = True
        server.start()
        print(f"Tablet display on http://{args.host}:{args.port}/"
              + ("   (sim: add ?debug=1 for presence buttons)" if args.sim else ""), flush=True)
        while not quit_event.wait(0.5):   # short waits so Ctrl+C is handled promptly
            pass
    finally:
        # Same order as main.py: stop the threads (a drink stops at the next step), then
        # switch every part off. The web server goes after the threads.
        if started:
            stop_threads(threads)
        run_all([server.stop] if server is not None else [])
        machine.cleanup()
    return 0


if __name__ == "__main__":
    sys.exit(main())
