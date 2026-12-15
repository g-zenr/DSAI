"""What the running model server says about itself, plus one ping to the worker."""
import re
import subprocess

from common.config import ROOT

SERVER_LOG = ROOT / "logs" / "ui-server.log"
BUFFER_RE = re.compile(r"(CUDA\d+|RPC\d+(?:\[[^\]]*\])?|CPU_Mapped)\s+(model|KV|compute) buffer size =\s+([\d.]+) MiB")


def parse_allocation(text):
    """{device: {"model"|"KV"|"compute": MiB}}. Zero lines from the sizing pass are ignored."""
    out = {}
    for device, kind, size in BUFFER_RE.findall(text):
        if float(size) > 0:
            out.setdefault(device.split("[")[0], {})[kind] = float(size)
    return out


def parse_layers(text, alloc):
    """{device: layers held}, from each device's share of the KV cache (equal size per layer)."""
    total = re.findall(r"\(\s*\d+ cells,\s*(\d+) layers", text)
    total = [int(n) for n in total]
    kv = {device: sizes["KV"] for device, sizes in alloc.items() if "KV" in sizes}
    if not total or not kv:
        return {}
    return {device: round(total[-1] * size / sum(kv.values())) for device, size in kv.items()}


def server_log():
    return SERVER_LOG.read_text(encoding="utf-8", errors="replace") if SERVER_LOG.exists() else ""


def ping_ms(ip):
    """Round trip in ms, or None when there is no reply."""
    try:
        out = subprocess.run(["ping", "-n", "1", "-w", "1000", ip], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(r"time[=<](\d+)ms", out)
    return int(match.group(1)) if match else None
