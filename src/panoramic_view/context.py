"""contextvars carrier, HTTP/env propagation, and subprocess_env helpers."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
import os
import time
from typing import Any, Iterator, Mapping

from .event import JsonlSink, NopSink, build_event

ENV_KEYS = {
    "journey_id": "PANORAMIC_JOURNEY_ID",
    "run_id": "PANORAMIC_RUN_ID",
    "correlation_id": "PANORAMIC_CORRELATION_ID",
    "workflow_id": "PANORAMIC_WORKFLOW_ID",
    "flow_id": "PANORAMIC_FLOW_ID",
    "cohort": "PANORAMIC_COHORT",
    "traceparent": "TRACEPARENT",
}

HEADER_KEYS = {
    "journey_id": "X-Panoramic-Journey-ID",
    "run_id": "X-Panoramic-Run-ID",
    "correlation_id": "X-Panoramic-Correlation-ID",
    "workflow_id": "X-Panoramic-Workflow-ID",
    "flow_id": "X-Panoramic-Flow-ID",
    "cohort": "X-Panoramic-Cohort",
    "traceparent": "traceparent",
}

_CURRENT_CARRIER: ContextVar[Carrier | None] = ContextVar("panoramic_carrier", default=None)


def _clean(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    trimmed = value.strip()
    return trimmed if trimmed else None


@dataclass(frozen=True, slots=True)
class Carrier:
    journey_id: str | None = None
    run_id: str | None = None
    correlation_id: str | None = None
    workflow_id: str | None = None
    flow_id: str | None = None
    cohort: str | None = None
    traceparent: str | None = None

    def to_env(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for field_name, env_key in ENV_KEYS.items():
            val = getattr(self, field_name)
            if val:
                out[env_key] = val
        return out

    def inject_headers(self, headers: dict[str, str] | None = None) -> dict[str, str]:
        target = dict(headers) if headers is not None else {}
        for field_name, hdr_key in HEADER_KEYS.items():
            val = getattr(self, field_name)
            if val:
                target[hdr_key] = val
        return target

    def apply_to_event(self, attrs: Mapping[str, Any]) -> dict[str, Any]:
        out = dict(attrs)
        if not out.get("journey_id") and self.journey_id:
            out["journey_id"] = self.journey_id
        if not out.get("run_id") and self.run_id:
            out["run_id"] = self.run_id
        if not out.get("correlation_id") and self.correlation_id:
            out["correlation_id"] = self.correlation_id
        if not out.get("workflow_id") and self.workflow_id:
            out["workflow_id"] = self.workflow_id
        if not out.get("flow_id") and self.flow_id:
            out["flow_id"] = self.flow_id
        if not out.get("cohort") and self.cohort:
            out["cohort"] = self.cohort
        if self.traceparent:
            otel = dict(out.get("otel") or {})
            otel.setdefault("traceparent", self.traceparent)
            out["otel"] = otel
        return out


def from_env(env: Mapping[str, str] | None = None) -> Carrier:
    src = env if env is not None else os.environ
    cohort = _clean(src.get(ENV_KEYS["cohort"]))
    return Carrier(
        journey_id=_clean(src.get(ENV_KEYS["journey_id"])),
        run_id=_clean(src.get(ENV_KEYS["run_id"])),
        correlation_id=_clean(src.get(ENV_KEYS["correlation_id"])),
        workflow_id=_clean(src.get(ENV_KEYS["workflow_id"])),
        flow_id=_clean(src.get(ENV_KEYS["flow_id"])),
        cohort=cohort if cohort in ("operational", "control") else None,
        traceparent=_clean(src.get(ENV_KEYS["traceparent"])) or _clean(src.get("traceparent")),
    )


def extract_headers(headers: Mapping[str, str]) -> Carrier:
    lowered = {k.lower(): v for k, v in headers.items()}
    cohort = _clean(lowered.get(HEADER_KEYS["cohort"].lower()))
    return Carrier(
        journey_id=_clean(lowered.get(HEADER_KEYS["journey_id"].lower())),
        run_id=_clean(lowered.get(HEADER_KEYS["run_id"].lower())),
        correlation_id=_clean(lowered.get(HEADER_KEYS["correlation_id"].lower())),
        workflow_id=_clean(lowered.get(HEADER_KEYS["workflow_id"].lower())),
        flow_id=_clean(lowered.get(HEADER_KEYS["flow_id"].lower())),
        cohort=cohort if cohort in ("operational", "control") else None,
        traceparent=_clean(lowered.get(HEADER_KEYS["traceparent"].lower())),
    )


def inject_headers(carrier: Carrier, headers: dict[str, str] | None = None) -> dict[str, str]:
    return carrier.inject_headers(headers)


def current_carrier() -> Carrier:
    return _CURRENT_CARRIER.get() or Carrier()


@contextmanager
def with_carrier(carrier: Carrier) -> Iterator[Carrier]:
    token = _CURRENT_CARRIER.set(carrier)
    try:
        yield carrier
    finally:
        _CURRENT_CARRIER.reset(token)


@contextmanager
def with_run(
    *,
    journey_id: str,
    run_id: str,
    workflow_id: str,
    flow_id: str,
    cohort: str = "operational",
    correlation_id: str | None = None,
    traceparent: str | None = None,
) -> Iterator[Carrier]:
    carrier = Carrier(
        journey_id=journey_id,
        run_id=run_id,
        correlation_id=correlation_id,
        workflow_id=workflow_id,
        flow_id=flow_id,
        cohort=cohort,
        traceparent=traceparent,
    )
    with with_carrier(carrier):
        yield carrier


@contextmanager
def gate(
    gate_id: str,
    *,
    service_name: str,
    sink: JsonlSink | NopSink | None = None,
    checkpoint_id: str | None = None,
    owner: str | None = None,
    carrier: Carrier | None = None,
) -> Iterator[dict[str, Any]]:
    active = carrier or current_carrier()
    started = time.monotonic()
    outcome = "ok"
    disposition = "continued"
    error_code: str | None = None
    try:
        state: dict[str, Any] = {"disposition": disposition, "outcome": outcome}
        yield state
        disposition = str(state.get("disposition", disposition))
        outcome = str(state.get("outcome", outcome))
        error_code = state.get("error_code")
    except Exception as exc:
        outcome = "failed"
        disposition = "failed"
        error_code = type(exc).__name__
        raise
    finally:
        duration_ms = round((time.monotonic() - started) * 1000.0, 2)
        payload = active.apply_to_event(
            {
                "checkpoint_id": checkpoint_id or gate_id,
                "outcome": outcome,
                "error_code": error_code,
                "boundary": {"role": "gate"},
                "gate": {
                    "gate_id": gate_id,
                    "disposition": disposition,
                    "owner": owner,
                },
                "timing": {"duration_ms": duration_ms},
                "service": {"name": service_name},
            }
        )
        if sink is not None:
            sink.emit(payload)
        else:
            build_event(**payload)


def subprocess_env(
    base_env: Mapping[str, str] | None = None,
    carrier: Carrier | None = None,
) -> dict[str, str]:
    merged = dict(base_env if base_env is not None else os.environ)
    merged.update((carrier or current_carrier()).to_env())
    return merged
