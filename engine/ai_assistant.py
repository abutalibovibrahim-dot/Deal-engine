"""AI assistant layer (SPEC section 8) — extraction and summarisation ONLY.

Architectural rule #5: the AI layer never decides anything. It extracts, drafts,
and summarises. Hurdle rates, scoring, and verdicts are deterministic code
elsewhere. Nothing here writes to the database; every output is a draft for the
user's review.

The Anthropic API key is read from ``.env`` (``ANTHROPIC_API_KEY``) and is used
ONLY in this module. It is never hardcoded and never committed.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any

# Default to a current, capable Claude model for extraction/summarisation.
DEFAULT_MODEL = "claude-sonnet-5"


class AIUnavailable(RuntimeError):
    """Raised when the AI layer cannot run (missing key or SDK)."""


@dataclass
class ListingDraft:
    """Draft extraction from a listing — for review, never auto-saved."""

    fields: dict[str, Any] = field(default_factory=dict)
    risks: list[str] = field(default_factory=list)
    notes: str = ""
    is_draft: bool = True
    model: str = DEFAULT_MODEL


def _load_api_key() -> str:
    """Load ANTHROPIC_API_KEY from environment/.env. Raise if absent."""
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass  # dotenv optional; env var may already be set
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise AIUnavailable(
            "ANTHROPIC_API_KEY not found. Copy .env.example to .env and add your key. "
            "The rest of the tool works without it — only the AI assistant needs it."
        )
    return key


def _client():
    """Construct an Anthropic client, or raise :class:`AIUnavailable`."""
    key = _load_api_key()
    try:
        from anthropic import Anthropic
    except ImportError as exc:  # pragma: no cover - env dependent
        raise AIUnavailable(
            "The 'anthropic' package is not installed. Run: pip install anthropic"
        ) from exc
    return Anthropic(api_key=key)


def _extract_json(text: str) -> dict[str, Any]:
    """Pull the first JSON object out of a model response."""
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("No JSON object found in model response.")
    return json.loads(text[start : end + 1])


LISTING_SYSTEM = (
    "You are an extraction assistant for a real-estate underwriting tool. "
    "Extract ONLY what the listing states or clearly implies. Never invent a "
    "number. If a field is absent, use null. Flag risks that affect underwriting: "
    "leasehold complications, tenant in place, structural language, unclear title, "
    "disputed areas, or anything that would change timeline or cost. You do not "
    "value the property or make a recommendation — extraction only."
)

LISTING_INSTRUCTION = (
    "Return a single JSON object with keys: "
    "`fields` (object with area_m2, asking_price, location, condition, floor, "
    "has_lift, has_outdoor, has_parking — use null when unknown), "
    "`risks` (array of short strings), and `notes` (string). "
    "Return JSON only, no prose.\n\nLISTING:\n"
)


def extract_listing(listing_text: str, *, model: str = DEFAULT_MODEL) -> ListingDraft:
    """Extract structured underwriting inputs and risk flags from a listing.

    Args:
        listing_text: Pasted listing text (or a URL's fetched content).
        model: Claude model id.

    Returns:
        A :class:`ListingDraft`. Always a draft — the caller must review before
        anything is saved. Nothing is written to the database here.

    Raises:
        AIUnavailable: If the API key or SDK is missing.
    """
    client = _client()
    resp = client.messages.create(
        model=model,
        max_tokens=1024,
        system=LISTING_SYSTEM,
        messages=[{"role": "user", "content": LISTING_INSTRUCTION + listing_text}],
    )
    text = "".join(block.text for block in resp.content if block.type == "text")
    data = _extract_json(text)
    return ListingDraft(
        fields=data.get("fields", {}),
        risks=data.get("risks", []),
        notes=data.get("notes", ""),
        model=model,
    )


RADAR_SYSTEM = (
    "You summarise changes in real-estate market scores in plain language for an "
    "underwriter. Describe what changed between the quarters and what it might "
    "mean. Do not recommend buying or selling and do not invent figures beyond "
    "those provided."
)


def summarise_radar(
    current: list[dict[str, Any]],
    previous: list[dict[str, Any]] | None = None,
    *,
    model: str = DEFAULT_MODEL,
) -> str:
    """Summarise how market snapshots changed vs the previous quarter.

    Args:
        current: List of scored-market dicts for the latest quarter.
        previous: The prior quarter's scored-market dicts, if available.
        model: Claude model id.

    Returns:
        A plain-language summary string (a draft, for the user's reading).

    Raises:
        AIUnavailable: If the API key or SDK is missing.
    """
    client = _client()
    payload = json.dumps({"current": current, "previous": previous}, ensure_ascii=False)
    resp = client.messages.create(
        model=model,
        max_tokens=1024,
        system=RADAR_SYSTEM,
        messages=[
            {
                "role": "user",
                "content": (
                    "Here are the latest market scores and the previous quarter's "
                    "(or null). Summarise the notable moves and what they might "
                    f"imply for capital allocation.\n\n{payload}"
                ),
            }
        ],
    )
    return "".join(block.text for block in resp.content if block.type == "text")
