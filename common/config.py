"""Configuration from .env.example, then .env, then environment variables."""
import ipaddress
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class ConfigError(ValueError):
    pass


def parse_env(text):
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            out[key.strip()] = value.strip()
    return out


def validate(cfg):
    for key in ("COORDINATOR_PORT", "DASHBOARD_PORT", "WORKER_PORT"):
        if not cfg[key].isdigit() or not 1 <= int(cfg[key]) <= 65535:
            raise ConfigError(f"{key} must be a port number")
    for key in ("CONTEXT_SIZE", "MAX_GENERATION_TOKENS", "BENCHMARK_REPETITIONS"):
        if not cfg[key].isdigit() or int(cfg[key]) < 1:
            raise ConfigError(f"{key} must be a positive integer")
    if int(cfg["MAX_GENERATION_TOKENS"]) >= int(cfg["CONTEXT_SIZE"]):
        raise ConfigError("MAX_GENERATION_TOKENS must be smaller than CONTEXT_SIZE")
    if cfg["ENABLE_REMOTE_RPC"].lower() == "true":
        try:
            ip = ipaddress.ip_address(cfg["WORKER_IP"])
        except ValueError as exc:
            raise ConfigError("WORKER_IP must be an IP address") from exc
        if not ip.is_private or ip.is_unspecified:
            raise ConfigError("WORKER_IP must be a private address")
    return cfg


def load(env_file=None, environ=None):
    environ = os.environ if environ is None else environ
    cfg = parse_env((ROOT / ".env.example").read_text(encoding="utf-8"))
    env_file = Path(env_file) if env_file else ROOT / ".env"
    if env_file.exists():
        cfg.update(parse_env(env_file.read_text(encoding="utf-8")))
    cfg.update({k: v for k, v in environ.items() if k in cfg})
    return validate({k: os.path.expandvars(v) for k, v in cfg.items()})
