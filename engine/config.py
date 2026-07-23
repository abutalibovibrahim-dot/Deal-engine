"""Configuration loading and rate resolution.

Architectural rule #2: everything country-specific lives in config; the engine
never hardcodes a rate. Architectural rule #3: no invented numbers — every rate
node carries a ``verified`` flag, and any unverified value the engine touches is
surfaced as a warning.

This module is pure: it reads YAML files and returns plain dicts plus a small
:class:`ResolvedRate` helper. It contains no financial logic and no I/O beyond
reading config files.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

# Config lives at <repo-root>/config. This file is <repo-root>/engine/config.py.
CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"
COUNTRIES_DIR = CONFIG_DIR / "countries"


@dataclass(frozen=True)
class ResolvedRate:
    """A single numeric assumption resolved from config, with provenance.

    Attributes:
        label: Human-readable name of the cost/rate line.
        value: The number the engine uses (a rate, amount, or factor).
        kind: The ``type`` field from config (percentage, amount, ...).
        verified: True only once confirmed with counsel/fiduciary.
        source: Where the number came from / what still needs confirming.
    """

    label: str
    value: float
    kind: str
    verified: bool
    source: str

    @property
    def is_to_verify(self) -> bool:
        """True when this value must still be confirmed before it is trusted."""
        return not self.verified


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Config file {path} did not parse to a mapping.")
    return data


@lru_cache(maxsize=None)
def load_country_profile(code: str) -> dict[str, Any]:
    """Load a country profile by ISO-ish code (e.g. ``PT``) or filename stem.

    Args:
        code: Country code (``PT``/``CH``/``ES``) or the yaml stem
            (``portugal``). Case-insensitive.

    Returns:
        The parsed profile as a nested dict.
    """
    key = code.strip().lower()
    code_to_stem = {"pt": "portugal", "ch": "switzerland", "es": "spain"}
    stem = code_to_stem.get(key, key)
    return _read_yaml(COUNTRIES_DIR / f"{stem}.yaml")


@lru_cache(maxsize=None)
def load_business_config() -> dict[str, Any]:
    """Load the country-agnostic business rules config."""
    return _read_yaml(CONFIG_DIR / "business.yaml")


@lru_cache(maxsize=None)
def load_radar_config() -> dict[str, Any]:
    """Load the market radar config and validate that weights sum to 1.0."""
    cfg = _read_yaml(CONFIG_DIR / "radar.yaml")
    weights = cfg.get("weights", {})
    total = sum(weights.values())
    if abs(total - 1.0) > 1e-6:
        raise ValueError(f"radar.yaml weights must sum to 1.0, got {total:.4f}")
    return cfg


def available_country_codes() -> list[str]:
    """Return the country codes for which a profile exists."""
    stem_to_code = {"portugal": "PT", "switzerland": "CH", "spain": "ES"}
    codes = []
    for path in sorted(COUNTRIES_DIR.glob("*.yaml")):
        codes.append(stem_to_code.get(path.stem, path.stem.upper()))
    return codes


def resolve_rate(node: dict[str, Any], label: str) -> ResolvedRate:
    """Turn a config rate node into a :class:`ResolvedRate`.

    A rate node stores its number under ``rate``, ``amount``, or ``value``
    (checked in that order), plus ``type``, ``verified`` and ``source``.

    Args:
        node: The mapping for a single rate line from config.
        label: Human-readable label for the resulting cost line.

    Returns:
        A :class:`ResolvedRate`.

    Raises:
        KeyError: If the node holds no numeric field.
    """
    for field in ("rate", "amount", "value"):
        if field in node:
            value = float(node[field])
            break
    else:
        raise KeyError(
            f"Config node '{label}' has no numeric field (rate/amount/value): {node}"
        )
    return ResolvedRate(
        label=label,
        value=value,
        kind=str(node.get("type", "amount")),
        verified=bool(node.get("verified", False)),
        source=str(node.get("source", "")),
    )


def clear_caches() -> None:
    """Clear cached config (used by tests and after editing assumptions)."""
    load_country_profile.cache_clear()
    load_business_config.cache_clear()
    load_radar_config.cache_clear()
