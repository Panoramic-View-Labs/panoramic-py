"""Narrative contracts and POSIWID tension evaluation for panoramic.catalog.v1."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence


@dataclass(frozen=True)
class NarrativeContract:
    """Stated purpose, verifiable promise, and external assumptions for a workflow."""

    stated_purpose: str
    promise: str
    narrative_id: str | None = None
    consequence_if_broken: str | None = None
    assumptions: tuple[str, ...] = field(default_factory=tuple)
    non_goals: tuple[str, ...] = field(default_factory=tuple)
    acceptable_interrupts: tuple[str, ...] = field(default_factory=tuple)
    dialogue_prompt: str | None = None
    owner_role: str | None = None
    reviewed_at: str | None = None


def evaluate_narrative_tension(
    contract: NarrativeContract | None,
    events: Sequence[Mapping[str, Any]],
    *,
    wait_alert_ms: float = 5000.0,
) -> dict[str, Any]:
    """Compare a stated NarrativeContract against runtime panoramic.event.v1 events."""
    if contract is None or not contract.stated_purpose.strip() or not contract.promise.strip():
        return {
            "tension": "unknown",
            "headline": "No stated narrative contract linked",
            "observed_summary": f"Observed {len(events)} event(s), without a complete stated_purpose and promise.",
        }
    if not events:
        return {
            "tension": "unknown",
            "headline": "NO DATA to test stated promise",
            "observed_summary": f"Stated promise '{contract.promise}' has 0 observed events.",
        }

    open_pairs: dict[str, str] = {}
    closed_pairs: set[str] = set()
    error_count = 0
    max_wait_ms = 0.0

    for ev in events:
        boundary = ev.get("boundary") if isinstance(ev.get("boundary"), Mapping) else {}
        pair_id = str(boundary.get("pair_id") or ev.get("pair_id") or "").strip()
        role = str(boundary.get("role") or ev.get("role") or "").strip()
        if pair_id:
            if role == "ingress" and pair_id not in closed_pairs:
                open_pairs[pair_id] = str(ev.get("checkpoint_id") or "")
            elif role in {"egress", "error", "interrupt"}:
                closed_pairs.add(pair_id)
                open_pairs.pop(pair_id, None)
        if role in {"error", "interrupt"} or str(ev.get("outcome") or "") in {"failed", "error"}:
            error_count += 1
        timing = ev.get("timing") if isinstance(ev.get("timing"), Mapping) else {}
        wait_val = timing.get("queue_wait_ms")
        if isinstance(wait_val, (int, float)) and wait_val > max_wait_ms:
            max_wait_ms = float(wait_val)

    if open_pairs:
        return {
            "tension": "broken_promise",
            "headline": f"Broken Promise: {len(open_pairs)} open boundary pair(s)",
            "observed_summary": f"{len(open_pairs)} seam(s) opened ingress without closure; closed={len(closed_pairs)}.",
            "assumptions": list(contract.assumptions),
        }
    if error_count > 0:
        return {
            "tension": "broken_promise",
            "headline": f"Explicit Interrupt / Error ({error_count} event(s))",
            "observed_summary": f"Acceptable interrupts: {', '.join(contract.acceptable_interrupts) or 'none'}.",
            "assumptions": list(contract.assumptions),
        }
    if max_wait_ms > wait_alert_ms:
        return {
            "tension": "unaccounted_delay",
            "headline": f"Unaccounted Delay: queue wait reached {round(max_wait_ms)} ms",
            "observed_summary": f"All {len(closed_pairs)} pair(s) closed, yet queue wait exceeded {round(wait_alert_ms)} ms.",
            "assumptions": list(contract.assumptions),
        }
    return {
        "tension": "aligned",
        "headline": f"Aligned: {len(closed_pairs)} closed pair(s) fulfill stated promise",
        "observed_summary": f"Zero open seams across {len(events)} event(s); assumptions intact ({len(contract.assumptions)}).",
        "assumptions": list(contract.assumptions),
    }
