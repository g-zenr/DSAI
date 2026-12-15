"""Serve only acer-worker.zip on the LAN for 30 minutes. Plain HTTP: check the SHA-256 after downloading."""
import hashlib
import secrets
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ZIP = Path(__file__).resolve().parent.parent / "artifacts" / "acer-worker.zip"
HOST = sys.argv[1] if len(sys.argv) > 1 else "192.168.0.174"
PORT = 8800
MINUTES = 30


def main():
    data = ZIP.read_bytes()
    path = f"/{secrets.token_hex(3)}/{ZIP.name}"

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != path:
                return self.send_error(404)
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"URL: http://{HOST}:{PORT}{path}")
    print(f"SHA-256: {hashlib.sha256(data).hexdigest()}", flush=True)
    timer = threading.Timer(MINUTES * 60, server.shutdown)
    timer.daemon = True
    timer.start()
    server.serve_forever()


if __name__ == "__main__":
    main()
