"""Unit tests. No GPU, model or network needed; hardware output is canned (mocked)."""
import pytest

from common import config, logging as jlog, telemetry
from coordinator import allocation, benchmark, runtime
from coordinator.allocation import Node


def cfg(**over):
    return config.load(env_file="missing.env", environ=over)


def test_defaults_are_valid_and_rpc_off():
    assert cfg()["ENABLE_REMOTE_RPC"] == "false"


@pytest.mark.parametrize("over", [
    {"WORKER_PORT": "0"}, {"CONTEXT_SIZE": "x"}, {"MAX_GENERATION_TOKENS": "2048"},
    {"ENABLE_REMOTE_RPC": "true", "WORKER_IP": "8.8.8.8"},
    {"ENABLE_REMOTE_RPC": "true", "WORKER_IP": "0.0.0.0"},
])
def test_invalid_config_rejected(over):
    with pytest.raises(config.ConfigError):
        cfg(**over)


def test_device_parse_and_selection():
    devices = runtime.parse_devices(
        "Available devices:\n  Vulkan0: Intel(R) UHD Graphics (8000 MiB, 7000 MiB free)\n"
        "  Vulkan1: NVIDIA GeForce RTX 4050 Laptop GPU (6140 MiB, 5080 MiB free)\n")
    assert runtime.select_device(devices, "RTX 4050")["id"] == "Vulkan1"
    with pytest.raises(runtime.RuntimeError_):
        runtime.select_device(devices, "RTX 2050")


def test_rpc_command_requires_opt_in(monkeypatch):
    monkeypatch.setattr(runtime, "server_exe", lambda c: "llama-server.exe")
    with pytest.raises(runtime.RuntimeError_):
        runtime.build_command(cfg(), ["CUDA0"], rpc="192.168.0.149:50052")
    cmd = runtime.build_command(cfg(ENABLE_REMOTE_RPC="true"), ["CUDA0", "RPC0"], "60,40", "192.168.0.149:50052")
    assert cmd[cmd.index("--tensor-split") + 1] == "60,40"
    assert cmd[cmd.index("--host") + 1] == "127.0.0.1"


def test_planner_prefers_fast_gpu():
    assert allocation.plan([Node("a", 5500, speed=2), Node("b", 3900)], 2400) == {"a": 1.0}


def test_planner_splits_and_ratio_order():
    shares = allocation.plan([Node("a", 5500, 2), Node("b", 3900)], 6000)
    assert sum(shares.values()) == pytest.approx(1)
    assert allocation.tensor_split(shares, ["b", "a"]) == "25,75"


def test_planner_refuses_overflow_and_unavailable():
    with pytest.raises(ValueError):
        allocation.plan([Node("a", 5500), Node("b", 3900, available=False)], 6000)


def test_log_sanitized():
    assert jlog.sanitize({"prompt": "x", "duration_ms": 1}) == {"prompt": "[redacted]", "duration_ms": 1}


def test_smi_parse_keeps_unavailable_as_none():
    gpu = telemetry.parse_smi("RTX, 1.0, 6141, 350, 5791, [N/A], 49\n")[0]
    assert gpu["util_pct"] is None and gpu["free_mib"] == 5791


def test_benchmark_summary():
    out = benchmark.summarize([{"ttft_ms": 1}, {"ttft_ms": 3}, {"ttft_ms": None}])
    assert out["ttft_ms"] == {"median": 2, "min": 1, "max": 3} and out["latency_ms"] is None


def test_smi_parse_decimal_temperature():
    assert telemetry.parse_smi("RTX, 1.0, 6141, 268, 5653, 0, 46.41\n")[0]["temp_c"] == 46


def test_allocation_parse_ignores_sizing_pass():
    from coordinator import split
    out = split.parse_allocation(
        "load_tensors:        CUDA0 model buffer size =     0.00 MiB\n"
        "load_tensors:        CUDA0 model buffer size =  1313.38 MiB\n"
        "load_tensors: RPC0[192.168.0.149:50052] model buffer size =  1062.53 MiB\n")
    assert out == {"CUDA0": {"model": 1313.38}, "RPC0": {"model": 1062.53}}


def test_prompt_tokens_counts_cached():
    assert runtime.prompt_tokens({"prompt_n": 20, "cache_n": 2}) == 22
    assert runtime.prompt_tokens({}) is None


def test_layers_from_kv_share():
    from coordinator import split
    text = "llama_kv_cache: size = 144.00 MiB (  1024 cells,  36 layers,  1/1 seqs)"
    assert split.parse_layers(text, {"CUDA0": {"KV": 92.0}, "RPC0": {"KV": 52.0}}) == {"CUDA0": 23, "RPC0": 13}
    assert split.parse_layers("", {}) == {}


def test_answer_length_asks_for_brevity_and_respects_the_limit():
    from coordinator import runtime
    cfg = {"MAX_GENERATION_TOKENS": "512", "TEMPERATURE": "0"}
    short = runtime.chat_request(cfg, "hi", "short")
    assert short["max_tokens"] == 200 and short["messages"][0]["role"] == "system"
    full = runtime.chat_request(cfg, "hi")
    assert full["max_tokens"] == 512 and [m["role"] for m in full["messages"]] == ["user"]
    assert runtime.chat_request({**cfg, "MAX_GENERATION_TOKENS": "64"}, "hi", "medium")["max_tokens"] == 64


def test_chat_history_is_passed_on_and_checked():
    import pytest
    from coordinator import runtime
    cfg = {"MAX_GENERATION_TOKENS": "2048", "TEMPERATURE": "0"}
    talk = [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}, {"role": "user", "content": "c"}]
    body = runtime.chat_request(cfg, talk, "full")
    assert body["messages"] == talk and body["cache_prompt"] is True and body["max_tokens"] == 2048
    for bad in ([], talk[:2], [{"role": "system", "content": "x"}], "not-a-list-of-dicts".split("-")):
        with pytest.raises(ValueError):
            runtime.check_messages(bad)
