"""Loopback-only dashboard. Run: python -m coordinator.main"""
import common.clients
import common.http_session
import common.transport
import common.session
import json
import platform
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from common import config, telemetry
from common.config import ROOT
from common.logging import get_logger
from coordinator import runtime, split

log = get_logger("coordinator")
STATIC = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/styles.css": ("styles.css", "text/css")}


def status(cfg):
    state = runtime.server_state(cfg)
    ready = state == "ready"
    text = split.server_log() if ready else ""
    alloc = split.parse_allocation(text)
    shared = any(device.startswith("RPC") for device in alloc)
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "inference_server": state,
        "execution_mode": "both laptops" if shared else ("ROG only" if ready else ("loading" if state == "loading" else "stopped")),
        "model": Path(cfg["MODEL_PATH"]).name, "connected_nodes": 2 if shared else 1,
        "allocation": alloc, "layers": split.parse_layers(text, alloc), "ping_ms": split.ping_ms(cfg["WORKER_IP"]),
        "nodes": [
            {"name": platform.node(), "role": "coordinator", "state": "live", "gpus": telemetry.gpus()},
            {"name": "Acer worker", "role": "worker", "state": "holding model layers" if shared else "not in use",
             "ip": cfg["WORKER_IP"], "gpus": []},
        ],
    }


def results():
    out = []
    for path in sorted((ROOT / "results").glob("B*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        out.append({k: data.get(k) for k in ("test_id", "timestamp", "execution_mode", "model",
                                             "load_ms", "gpu_peak", "summary", "errors")})
    return out


def log_tail(n=50):
    path = ROOT / "logs" / "app.jsonl"
    return path.read_text(encoding="utf-8").splitlines()[-n:] if path.exists() else []


class Handler(BaseHTTPRequestHandler):
    cfg = None

    def send(self, code, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Security-Policy", "default-src 'self'")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        # Rejects DNS rebinding: only loopback host names are served.
        return self.headers.get("Host", "").rsplit(":", 1)[0] in ("127.0.0.1", "localhost")

    def do_GET(self):
        if not self.allowed():
            return self.send(403, {"error": "forbidden host"})
        if self.path in STATIC:
            name, kind = STATIC[self.path]
            return self.send(200, (ROOT / "dashboard" / name).read_bytes(), kind)
        if self.path == "/api/status":
            return self.send(200, status(self.cfg))
        if self.path == "/api/results":
            return self.send(200, results())
        if self.path == "/api/logs":
            return self.send(200, log_tail())
        self.send(404, {"error": "not found"})

    def do_POST(self):
        # A JSON content type forces a CORS preflight, which this server never approves.
        if not self.allowed() or self.headers.get("Content-Type") != "application/json":
            return self.send(403, {"error": "forbidden"})
        if self.path != "/api/infer":
            return self.send(404, {"error": "not found"})
        streaming = False

        def emit(item):
            nonlocal streaming
            if not streaming:
                # No Content-Length: the closed connection marks the end of the stream.
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson")
                self.end_headers()
                streaming = True
            self.wfile.write(json.dumps(item).encode() + b"\n")
            self.wfile.flush()

        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 64000:
                raise ValueError("request too large or empty")
            request = json.loads(self.rfile.read(size))
            chat = request["messages"] if "messages" in request else str(request["prompt"])
            length = request.get("length", "full")
            if length not in runtime.LENGTHS:
                raise ValueError("unknown answer length")
            on_piece = (lambda piece: emit({"piece": piece})) if request.get("stream") else None
            result = runtime.complete(self.cfg, chat, length, on_piece)
            log.info("inference_complete", extra={"fields": {"latency_ms": result["latency_ms"]}})
            if on_piece:
                emit({"done": result})
            else:
                self.send(200, result)
        except (ValueError, KeyError, TypeError) as exc:
            self.send(400, {"error": str(exc)})
        except OSError as exc:
            log.error("inference_failed", extra={"fields": {"detail": str(exc)}})
            error = {"error": f"inference server unavailable: {exc}"}
            try:
                emit(error) if streaming else self.send(502, error)
            except OSError:
                pass  # the browser closed the page

    def log_message(self, *args):
        pass


def main():
    Handler.cfg = config.load()
    port = int(Handler.cfg["DASHBOARD_PORT"])
    log.info("coordinator_started", extra={"fields": {"port": port}})
    print(f"Dashboard: http://127.0.0.1:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
