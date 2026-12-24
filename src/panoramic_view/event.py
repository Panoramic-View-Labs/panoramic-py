"""panoramic.event.v1 builder, validator, metric label filter, and JSONL sink."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import threading
from typing import Any, Mapping
import uuid

from .semconv import (
    METRIC_SAFE_ATTRIBUTES,
    PANORAMIC_BOUNDARY_ROLE,
    PANORAMIC_CHECKPOINT_ID,
    PANORAMIC_COHORT,
    PANORAMIC_COMPONENT,
    PANORAMIC_FLOW_ID,
    PANORAMIC_GATE_DISPOSITION,
    PANORAMIC_GATE_ID,
    PANORAMIC_OUTCOME,
    PANORAMIC_STAGE,
    PANORAMIC_SURFACE,
    PANORAMIC_WORKFLOW_ID,
)

PANORAMIC_EVENT_SCHEMA_V1 = "panoramic.event.v1"

VALID_COHORTS = frozenset({"operational", "control"})
VALID_ROLES = frozenset({"ingress", "egress", "handoff", "gate", "checkpoint", "interrupt", "error"})
VALID_DISPOSITIONS = frozenset({"continued", "held", "deferred", "rejected", "failed"})


class ValidationError(ValueError):
    """Raised when an event violates panoramic.event.v1 invariants."""


def _compact(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _compact(v) for k, v in obj.items() if v is not None}
    return obj


def build_event(**attrs: Any) -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    ev: dict[str, Any] = {
        "schema_version": PANORAMIC_EVENT_SCHEMA_V1,
        "observation_id": attrs.pop("observation_id", None) or str(uuid.uuid4()),
        "observed_at": attrs.pop("observed_at", None) or now,
        "attempt": attrs.pop("attempt", None) or 1,
    }
    ev.update(attrs)
    ev["schema_version"] = PANORAMIC_EVENT_SCHEMA_V1
    return _compact(ev)


def validate_event(ev: Mapping[str, Any]) -> Mapping[str, Any]:
    errors: list[str] = []
    if ev.get("schema_version") != PANORAMIC_EVENT_SCHEMA_V1:
        errors.append(f"schema_version must be {PANORAMIC_EVENT_SCHEMA_V1}")

    for field in ("observation_id", "observed_at", "journey_id", "run_id", "workflow_id", "flow_id", "checkpoint_id", "outcome"):
        val = ev.get(field)
        if not isinstance(val, str) or not val.strip():
            errors.append(f"{field} is required")

    svc = ev.get("service")
    if not isinstance(svc, Mapping) or not isinstance(svc.get("name"), str) or not svc["name"].strip():
        errors.append("service.name is required")

    if ev.get("cohort") not in VALID_COHORTS:
        errors.append("cohort must be operational or control")

    boundary = ev.get("boundary")
    if boundary is not None:
        if not isinstance(boundary, Mapping) or boundary.get("role") not in VALID_ROLES:
            errors.append("boundary.role is invalid")

    gate = ev.get("gate")
    if gate is not None:
        if not isinstance(gate, Mapping) or not str(gate.get("gate_id") or "").strip():
            errors.append("gate.gate_id is required")
        if not isinstance(gate, Mapping) or gate.get("disposition") not in VALID_DISPOSITIONS:
            errors.append("gate.disposition is invalid")

    timing = ev.get("timing")
    if isinstance(timing, Mapping):
        for k, v in timing.items():
            if isinstance(v, (int, float)) and v < 0:
                errors.append(f"timing.{k} must be non-negative")

    if errors:
        raise ValidationError("; ".join(errors))
    return ev


def metric_labels(ev: Mapping[str, Any]) -> dict[str, str]:
    """Return only low-cardinality metric-safe attributes."""
    boundary = ev.get("boundary") if isinstance(ev.get("boundary"), Mapping) else {}
    gate = ev.get("gate") if isinstance(ev.get("gate"), Mapping) else {}
    candidates = {
        PANORAMIC_WORKFLOW_ID: ev.get("workflow_id"),
        PANORAMIC_FLOW_ID: ev.get("flow_id"),
        PANORAMIC_COHORT: ev.get("cohort"),
        PANORAMIC_CHECKPOINT_ID: ev.get("checkpoint_id"),
        PANORAMIC_OUTCOME: ev.get("outcome"),
        PANORAMIC_STAGE: ev.get("stage"),
        PANORAMIC_COMPONENT: ev.get("component"),
        PANORAMIC_SURFACE: ev.get("surface"),
        PANORAMIC_BOUNDARY_ROLE: boundary.get("role"),
        PANORAMIC_GATE_ID: gate.get("gate_id"),
        PANORAMIC_GATE_DISPOSITION: gate.get("disposition"),
    }
    return {
        k: str(v)
        for k, v in candidates.items()
        if k in METRIC_SAFE_ATTRIBUTES and v is not None and str(v) != ""
    }


class JsonlSink:
    """Thread-safe append-only JSONL sink."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path)
        self._lock = threading.Lock()

    def emit(self, event: Mapping[str, Any]) -> dict[str, Any]:
        built = build_event(**dict(event))
        validate_event(built)
        line = json.dumps(built, separators=(",", ":")) + "\n"
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(line)
        return built


class NopSink:
    def emit(self, event: Mapping[str, Any]) -> dict[str, Any]:
        built = build_event(**dict(event))
        validate_event(built)
        return built


def sink_from_env(env: Mapping[str, str] | None = None) -> JsonlSink | NopSink:
    source = env if env is not None else os.environ
    for key in ("PANORAMIC_SINK", "ZDOTS_APP_LOG"):
        path = (source.get(key) or "").strip()
        if path:
            return JsonlSink(path)
    return NopSink()
