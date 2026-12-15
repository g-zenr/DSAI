"""Deterministic layer-split planner. An estimate only: verify against runtime logs."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Node:
    name: str
    free_vram_mib: int
    speed: float = 1.0
    available: bool = True


def plan(nodes, model_mib, reserve_mib=1024):
    """Fill the fastest GPU first and give the remainder to the next ones.

    reserve_mib is held back on each device for KV cache and compute buffers.
    Returns {node name: share of model weights}; shares sum to 1.
    """
    if model_mib <= 0:
        raise ValueError("model_mib must be positive")
    usable = sorted((n for n in nodes if n.available and n.free_vram_mib > reserve_mib),
                    key=lambda n: (-n.speed, n.name))
    remaining, shares = model_mib, {}
    for node in usable:
        take = min(remaining, node.free_vram_mib - reserve_mib)
        shares[node.name] = take / model_mib
        remaining -= take
        if remaining <= 0:
            return shares
    raise ValueError(f"model does not fit: {remaining} MiB over the combined budget")


def tensor_split(shares, device_order):
    """--tensor-split values in the runtime's own device order."""
    return ",".join(f"{shares.get(name, 0) * 100:.0f}" for name in device_order)
