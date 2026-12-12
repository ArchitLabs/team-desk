"""What does a client offer a server? Look in front of it.

    python3 peek.py

Starts the older tutorial's server (server.py) on port
8000, listens on 8001, and passes every request on. When
a client introduces itself (initialize on the older
protocol, server/discover on the current one), it prints
which of three things the client says it can do.
"""
import http.client
import json
import os
import signal
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PEEK_PORT", 8001))
SERVER = int(os.environ.get("TUTORIAL_PORT", 8000))
ASKED = ("sampling", "roots", "elicitation")


def start() -> subprocess.Popen:
    """The older tutorial's server, its lines shown here."""
    server = subprocess.Popen(["uv", "run", "-q", "server.py"])
    while True:   # wait until it answers
        try:
            http.client.HTTPConnection("127.0.0.1", SERVER).request("GET", "/")
            return server
        except OSError:
            time.sleep(0.2)


def offers(body: bytes) -> tuple[str, str, dict] | None:
    """The method, the client's name and its capabilities, when
    the request is the client introducing itself."""
    try:
        msg = json.loads(body)
    except ValueError:
        return None
    params = msg.get("params") or {}
    if msg.get("method") == "initialize":
        return "initialize", params["clientInfo"]["name"], params["capabilities"]
    if msg.get("method") == "server/discover":
        meta = params.get("_meta") or {}
        name = (meta.get("io.modelcontextprotocol/clientInfo") or {}).get("name", "?")
        return "server/discover", name, meta.get(
            "io.modelcontextprotocol/clientCapabilities") or {}
    return None


class Peek(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def forward(self):
        size = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(size) if size else None
        if body and (seen := offers(body)):
            method, name, caps = seen
            said = ", ".join(f"{c} {'yes' if c in caps else 'no'}" for c in ASKED)
            print(f"{method:<16} {name}: {said}", flush=True)
        headers = {k: v for k, v in self.headers.items()
                   if k.lower() not in ("host", "connection")}
        up = http.client.HTTPConnection("127.0.0.1", SERVER)
        up.request(self.command, self.path, body, headers)
        reply = up.getresponse()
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

    def log_message(self, *args):   # the line above is the log
        pass


if __name__ == "__main__":
    # stopped by a signal: still stop the server
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lambda *_: sys.exit(0))
    server = start()
    print(f"peek on http://127.0.0.1:{PORT}/mcp", flush=True)
    try:
        ThreadingHTTPServer(("127.0.0.1", PORT), Peek).serve_forever()
    finally:
        server.terminate()
