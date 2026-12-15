"""Structured JSON logs with rotation. Prompts and secrets are redacted."""
import json
import logging
import logging.handlers
from datetime import datetime, timezone

from common.config import ROOT

REDACT = ("prompt", "response", "token", "password", "secret", "key", "authorization")


def sanitize(fields):
    return {k: "[redacted]" if k.lower() in REDACT else v for k, v in fields.items()}


class JsonFormatter(logging.Formatter):
    def format(self, record):
        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "node_id": "rog-coordinator",
            "component": record.name,
            "event": record.getMessage(),
        }
        event.update(sanitize(getattr(record, "fields", {})))
        return json.dumps(event)


def get_logger(component, level="INFO"):
    logger = logging.getLogger(component)
    if not logger.handlers:
        (ROOT / "logs").mkdir(exist_ok=True)
        handler = logging.handlers.RotatingFileHandler(
            ROOT / "logs" / "app.jsonl", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.setLevel(level)
    return logger
