"""One address in front of two copies of Team Desk.

    python3 proxy.py

Starts two copies of the same app (Team Desk's asgi.py,
one folder up), A on port 8001 and B on 8002, then
listens on 8000 and hands each request to the next copy
in turn. It reads headers only, never a body.
"""
import http.client
import itertools
import os
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PROXY_PORT", 8000))
DESK = os.environ.get("TEAMDESK_DIR", "..")   # Team Desk's folder
COPIES = {"A": int(os.environ.get("COPY_A", 8001)),
          "B": int(os.environ.get("COPY_B", 8002))}
turn = itertools.cycle(COPIES)
count = itertools.count(1)
lock = threading.Lock()


def start(name: str, port: int) -> subprocess.Popen:
    """One copy: the same Team Desk app on its own port."""
    log = open(f"{name.lower()}.log", "w")
    copy = subprocess.Popen(
        ["uv", "run", "--directory", DESK, "uvicorn",
         "asgi:app", "--port", str(port)],
        stdout=log, stderr=log)
    while True:   # wait until it answers
        try:
            http.client.HTTPConnection("127.0.0.1", port).request("GET", "/")
            break
        except OSError:
            time.sleep(0.2)
    print(f"copy {name}: Team Desk on port {port}", flush=True)
    return copy


class Proxy(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def forward(self):
        with lock:
            copy, n = next(turn), next(count)
        size = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(size) if size else None
        headers = {k: v for k, v in self.headers.items()
                   if k.lower() not in ("host", "connection")}
        up = http.client.HTTPConnection("127.0.0.1", COPIES[copy])
        up.request(self.command, self.path, body, headers)
        reply = up.getresponse()
        print(f"{n:>3}  {self.command:<6} {self.what():<24}"
              f" -> copy {copy}  {reply.status}", flush=True)
        self.send_response_only(reply.status)
        for k, v in reply.getheaders():
            if k.lower() not in ("connection", "content-length",
                                 "transfer-encoding"):
                self.send_header(k, v)
        self.send_header("Transfer-Encoding", "chunked")
        self.send_header("Connection", "close")
        self.end_headers()
        try:   # pass the reply through as it arrives (streams too)
            while chunk := reply.read1(65536):
                self.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk))
                self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
        except (BrokenPipeError, ConnectionResetError):
            pass   # the client closed a stream: normal
        up.close()

    do_GET = do_POST = do_DELETE = forward

    def what(self) -> str:
        """The request, from its headers alone."""
        method = self.headers.get("Mcp-Method")
        session = self.headers.get("Mcp-Session-Id")
        if method:
            return f"{method} {self.headers.get('Mcp-Name') or ''}"
        return f"session {session[:8]}" if session else "no session yet"

    def log_message(self, *args):   # the line above is the log
        pass


if __name__ == "__main__":
    # stopped by a signal: still stop both copies
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lambda *_: sys.exit(0))
    copies = [start(name, port) for name, port in COPIES.items()]
    print(f"one address: http://127.0.0.1:{PORT}/team-desk/mcp",
          flush=True)
    try:
        ThreadingHTTPServer(("127.0.0.1", PORT), Proxy).serve_forever()
    finally:
        for copy in copies:
            copy.terminate()
