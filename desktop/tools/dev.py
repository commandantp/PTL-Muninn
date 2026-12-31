#!/usr/bin/env python3
"""Work on the screens in a browser: serves ui/ and passes lines to a real engine.

    python3 desktop/tools/dev.py <a folder for trials>

The engine runs on the pretend computer of tools/pretend.py: no real drive is seen.
"""

import argparse
import http.server
import queue
import subprocess
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
listeners: list = []


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("folder")
    p.add_argument("--port", type=int, default=8765)
    a = p.parse_args()
    engine = subprocess.Popen([sys.executable, "-B", str(HERE / "tools/pretend.py"), a.folder],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def read() -> None:
        for raw in engine.stdout:
            line = raw.decode().strip()
            for one in list(listeners):
                one.put(line)

    threading.Thread(target=read, daemon=True).start()

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kw):
            super().__init__(*args, directory=str(HERE / "ui"), **kw)

        def log_message(self, *args) -> None:
            pass

        def end_headers(self) -> None:
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

        def do_GET(self) -> None:
            if self.path != "/lines":
                return super().do_GET()
            mine: queue.Queue = queue.Queue()
            listeners.append(mine)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.wfile.write(b": ok\n\n")
            try:
                while True:
                    self.wfile.write(f"data: {mine.get()}\n\n".encode())
                    self.wfile.flush()
            except OSError:
                listeners.remove(mine)

        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            engine.stdin.write(body.replace(b"\n", b" ") + b"\n")
            engine.stdin.flush()
            self.send_response(204)
            self.end_headers()

    http.server.ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
