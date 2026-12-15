"""One warm-up then N measured runs. Writes JSON and CSV to results/."""
import csv
import hashlib
import json
import statistics
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

from common import config, telemetry
from common.config import ROOT
from coordinator import runtime

PROMPT = "Explain distributed artificial intelligence in three short sentences."
METRICS = ("ttft_ms", "latency_ms", "prompt_tps", "generation_tps")


def summarize(runs):
    out = {}
    for key in METRICS:
        values = [r[key] for r in runs if r.get(key) is not None]
        out[key] = None if not values else {
            "median": round(statistics.median(values), 1),
            "min": round(min(values), 1), "max": round(max(values), 1)}
    return out


class Sampler(threading.Thread):
    """Peak GPU readings while the benchmark runs."""

    def __init__(self):
        super().__init__(daemon=True)
        self.done, self.peak = threading.Event(), {}

    def run(self):
        while not self.done.is_set():
            for gpu in telemetry.gpus():
                for key in ("used_mib", "util_pct", "temp_c"):
                    if gpu[key] is not None:
                        self.peak[key] = max(self.peak.get(key, 0), gpu[key])
            self.done.wait(0.5)


def sha256(path):
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def main(test_id="B01"):
    cfg = config.load()
    idle = telemetry.gpus()
    sampler = Sampler()
    sampler.start()
    runs, errors = [], []
    try:
        with runtime.server(cfg, log_name=f"{test_id}-server.log") as info:
            runtime.complete(cfg, PROMPT)  # warm-up, not recorded
            for i in range(int(cfg["BENCHMARK_REPETITIONS"])):
                try:
                    runs.append(runtime.complete(cfg, PROMPT))
                except OSError as exc:
                    errors.append({"run": i, "error": str(exc)})
    finally:
        sampler.done.set()
        sampler.join()
    report = {
        "test_id": test_id, "timestamp": datetime.now(timezone.utc).isoformat(),
        "execution_mode": "local", "runtime_dir": cfg["RUNTIME_DIR"],
        "model": Path(cfg["MODEL_PATH"]).name, "model_sha256": sha256(cfg["MODEL_PATH"]),
        "context": int(cfg["CONTEXT_SIZE"]), "max_tokens": int(cfg["MAX_GENERATION_TOKENS"]),
        "prompt": PROMPT, "devices": info["devices"], "load_ms": info["load_ms"],
        "gpu_idle": idle, "gpu_peak": sampler.peak, "summary": summarize(runs), "errors": errors,
        "outputs_identical": len({r["text"] for r in runs}) == 1 if runs else None, "runs": runs,
    }
    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    (out / f"{test_id}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    with open(out / f"{test_id}.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, ["run", *METRICS, "generated_tokens"], extrasaction="ignore")
        writer.writeheader()
        writer.writerows({"run": i, **r} for i, r in enumerate(runs, 1))
    print(json.dumps({k: report[k] for k in ("load_ms", "devices", "gpu_idle", "gpu_peak", "summary",
                                             "errors", "outputs_identical", "model_sha256")}, indent=1))
    print(runs[0]["text"] if runs else "NO OUTPUT")


if __name__ == "__main__":
    main(*sys.argv[1:2])
