"""Start and query llama-server on loopback. RPC is opt-in."""
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path

from common.config import ROOT
from common.logging import get_logger

log = get_logger("inference")
DEVICE_RE = re.compile(r"^\s*(\w+\d+):\s*(.+?)\s*\((\d+) MiB, (\d+) MiB free\)", re.M)


class RuntimeError_(Exception):
    pass


def parse_devices(text):
    return [{"id": m[0], "name": m[1], "total_mib": int(m[2]), "free_mib": int(m[3])}
            for m in DEVICE_RE.findall(text)]


def select_device(devices, match):
    found = [d for d in devices if match.lower() in d["name"].lower()]
    if len(found) != 1:
        raise RuntimeError_(f"expected exactly one device matching {match!r}, found {len(found)}")
    return found[0]


def runtime_env(cfg):
    env = dict(os.environ)
    extra = [cfg["RUNTIME_DIR"]]
    if cfg["BACKEND_DLL"]:
        env["GGML_BACKEND_PATH"] = cfg["BACKEND_DLL"]
        extra.append(str(Path(cfg["BACKEND_DLL"]).parent))
    env["PATH"] = os.pathsep.join(extra + [env.get("PATH", "")])
    return env


def server_exe(cfg):
    exe = Path(cfg["RUNTIME_DIR"]) / "llama-server.exe"
    if not exe.exists():
        raise RuntimeError_(f"llama-server.exe not found in {exe.parent}")
    return str(exe)


def list_devices(cfg, rpc=None):
    cmd = [server_exe(cfg), *(["--rpc", rpc] if rpc else []), "--list-devices"]
    done = subprocess.run(cmd, env=runtime_env(cfg), capture_output=True, text=True, timeout=60)
    if done.returncode:
        lines = (done.stderr or done.stdout).strip().splitlines()
        raise RuntimeError_(lines[0] if lines else f"exit code {done.returncode}")
    return parse_devices(done.stdout + done.stderr)


def build_command(cfg, devices, split=None, rpc=None):
    cmd = [server_exe(cfg), "-m", cfg["MODEL_PATH"], "--host", "127.0.0.1",
           "--port", cfg["COORDINATOR_PORT"], "-c", cfg["CONTEXT_SIZE"], "-ngl", "99",
           "--parallel", "1", "--device", ",".join(devices),
           "--cors-origins", f"http://127.0.0.1:{cfg['DASHBOARD_PORT']}", "--no-cors-credentials"]
    if rpc:
        if cfg["ENABLE_REMOTE_RPC"].lower() != "true":
            raise RuntimeError_("remote RPC is disabled (ENABLE_REMOTE_RPC=false)")
        cmd += ["--rpc", rpc, "--split-mode", "layer"]
        if split:
            cmd += ["--tensor-split", split]
    return cmd


def api(cfg, path, body=None, timeout=300):
    req = urllib.request.Request(
        f"http://127.0.0.1:{cfg['COORDINATOR_PORT']}{path}",
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout)


def prompt_tokens(timings):
    """Evaluated plus cached prompt tokens, as counted by the server."""
    if timings.get("prompt_n") is None:
        return None
    return timings["prompt_n"] + timings.get("cache_n", 0)


# A cap alone cuts answers mid-sentence, so shorter choices also ask the model to be brief.
LENGTHS = {"short": ("Answer in at most three sentences.", 200),
           "medium": ("Answer in under 150 words.", 300),
           "full": (None, None)}


def chat_request(cfg, chat, length="full"):
    instruction, cap = LENGTHS[length]
    limit = int(cfg["MAX_GENERATION_TOKENS"])
    system = [{"role": "system", "content": instruction}] if instruction else []
    messages = [{"role": "user", "content": chat}] if isinstance(chat, str) else check_messages(chat)
    return {"messages": [*system, *messages], "stream": True,
            "max_tokens": min(cap or limit, limit), "temperature": float(cfg["TEMPERATURE"]),
            "seed": 1, "cache_prompt": not isinstance(chat, str), "chat_template_kwargs": {"enable_thinking": False}}


def check_messages(messages):
    """Only plain user and assistant turns, ending with the user's question."""
    if not isinstance(messages, list) or not messages:
        raise ValueError("no messages")
    clean = []
    for m in messages:
        if not isinstance(m, dict) or m.get("role") not in ("user", "assistant") or not isinstance(m.get("content"), str):
            raise ValueError("bad message")
        clean.append({"role": m["role"], "content": m["content"]})
    if clean[-1]["role"] != "user":
        raise ValueError("the last message must be the user's")
    return clean


def complete(cfg, chat, length="full", on_piece=None):
    """One streamed chat completion with measured time to first token."""
    body = chat_request(cfg, chat, length)
    finish = None
    start, first, text, timings = time.perf_counter(), None, [], {}
    try:
        response = api(cfg, "/v1/chat/completions", body)
    except urllib.error.HTTPError as exc:
        if exc.code == 400:
            raise ValueError("This chat is too long for the model. Press New chat.") from exc
        raise
    with response as res:
        for raw in res:
            line = raw.decode("utf-8").strip()
            if not line.startswith("data: ") or line == "data: [DONE]":
                continue
            chunk = json.loads(line[6:])
            timings = chunk.get("timings", timings)
            for choice in chunk.get("choices", []):
                finish = choice.get("finish_reason") or finish
                piece = choice.get("delta", {}).get("content")
                if piece:
                    first = first or time.perf_counter()
                    text.append(piece)
                    if on_piece:
                        on_piece(piece)
    if finish is None:
        raise ConnectionError("the answer was cut off; the model server or the Acer link may have dropped")
    end = time.perf_counter()
    return {"text": "".join(text), "hit_limit": finish == "length",
            "ttft_ms": None if first is None else round((first - start) * 1000, 1),
            "latency_ms": round((end - start) * 1000, 1),
            "prompt_tps": timings.get("prompt_per_second"),
            "generation_tps": timings.get("predicted_per_second"),
            "generated_tokens": timings.get("predicted_n"),
            "prompt_tokens": prompt_tokens(timings)}


def server_state(cfg):
    """llama-server answers 503 on /health while the model is still loading."""
    try:
        api(cfg, "/health", timeout=2).close()
        return "ready"
    except urllib.error.HTTPError as exc:
        return "loading" if exc.code == 503 else "not running"
    except OSError:
        return "not running"


def serving(cfg):
    try:
        api(cfg, "/health", timeout=2)
        return True
    except OSError:
        return False


@contextmanager
def server(cfg, split=None, rpc=None, log_name="llama-server.log"):
    devices = list_devices(cfg, rpc)
    chosen = [select_device(devices, cfg["DEVICE_MATCH"])["id"]]
    chosen += [d["id"] for d in devices if d["id"].upper().startswith("RPC")]
    cmd = build_command(cfg, chosen, split, rpc)
    if serving(cfg):
        raise RuntimeError_(f"port {cfg['COORDINATOR_PORT']} is already serving; stop that server first")
    (ROOT / "logs").mkdir(exist_ok=True)
    started = time.perf_counter()
    with open(ROOT / "logs" / log_name, "w", encoding="utf-8") as out:
        proc = subprocess.Popen(cmd, env=runtime_env(cfg), stdout=out, stderr=subprocess.STDOUT)
        try:
            while not serving(cfg):
                if proc.poll() is not None:
                    raise RuntimeError_(f"llama-server exited {proc.returncode}; see logs/{log_name}")
                if time.perf_counter() - started > 180:
                    raise RuntimeError_("llama-server did not become ready in 180 s")
                time.sleep(0.5)
            load_ms = round((time.perf_counter() - started) * 1000)
            log.info("model_loaded", extra={"fields": {"duration_ms": load_ms, "devices": chosen}})
            yield {"load_ms": load_ms, "devices": chosen, "pid": proc.pid}
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
