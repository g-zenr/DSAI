"""GPU readings from nvidia-smi. Unavailable values are None, never guessed."""
import subprocess

FIELDS = ("name", "driver_version", "memory.total", "memory.used", "memory.free",
          "utilization.gpu", "temperature.gpu")
KEYS = ("name", "driver", "total_mib", "used_mib", "free_mib", "util_pct", "temp_c")


def _number(value):
    try:
        return round(float(value))
    except ValueError:
        return None


def parse_smi(text):
    gpus = []
    for line in text.strip().splitlines():
        values = [v.strip() for v in line.split(",")]
        if len(values) != len(KEYS):
            continue
        gpu = dict(zip(KEYS, values))
        for key in KEYS[2:]:
            gpu[key] = _number(gpu[key])
        gpus.append(gpu)
    return gpus


def gpus():
    try:
        out = subprocess.run(
            ["nvidia-smi", f"--query-gpu={','.join(FIELDS)}", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return parse_smi(out)
