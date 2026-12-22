"""Duck-typed OpenTelemetry span bridge (zero mandatory dependencies)."""

from __future__ import annotations

from typing import Any, Mapping

from .semconv import (
    PANORAMIC_BOUNDARY_PAIR_ID,
    PANORAMIC_BOUNDARY_ROLE,
    PANORAMIC_CHECKPOINT_ID,
    PANORAMIC_COHORT,
    PANORAMIC_COMPONENT,
    PANORAMIC_CORRELATION_ID,
    PANORAMIC_FLOW_ID,
    PANORAMIC_GATE_DISPOSITION,
    PANORAMIC_GATE_ID,
    PANORAMIC_JOURNEY_ID,
    PANORAMIC_OBSERVATION_ID,
    PANORAMIC_OUTCOME,
    PANORAMIC_RUN_ID,
    PANORAMIC_STAGE,
    PANORAMIC_SURFACE,
    PANORAMIC_WORKFLOW_ID,
)


def extract_otel_context(span: Any) -> dict[str, str] | None:
    if span is None or not hasattr(span, "get_span_context"):
        return None
    ctx = span.get_span_context()
    trace_id = getattr(ctx, "trace_id", 0)
    span_id = getattr(ctx, "span_id", 0)
    if not trace_id or not span_id:
        return None
    return {
        "trace_id": f"{trace_id:032x}" if isinstance(trace_id, int) else str(trace_id),
        "span_id": f"{span_id:016x}" if isinstance(span_id, int) else str(span_id),
    }


def span_attributes(ev: Mapping[str, Any]) -> dict[str, str]:
    boundary = ev.get("boundary") if isinstance(ev.get("boundary"), Mapping) else {}
    gate = ev.get("gate") if isinstance(ev.get("gate"), Mapping) else {}
    pairs = [
        (PANORAMIC_OBSERVATION_ID, ev.get("observation_id")),
        (PANORAMIC_JOURNEY_ID, ev.get("journey_id")),
        (PANORAMIC_RUN_ID, ev.get("run_id")),
        (PANORAMIC_CORRELATION_ID, ev.get("correlation_id")),
        (PANORAMIC_WORKFLOW_ID, ev.get("workflow_id")),
        (PANORAMIC_FLOW_ID, ev.get("flow_id")),
        (PANORAMIC_COHORT, ev.get("cohort")),
        (PANORAMIC_CHECKPOINT_ID, ev.get("checkpoint_id")),
        (PANORAMIC_OUTCOME, ev.get("outcome")),
        (PANORAMIC_STAGE, ev.get("stage")),
        (PANORAMIC_COMPONENT, ev.get("component")),
        (PANORAMIC_SURFACE, ev.get("surface")),
        (PANORAMIC_BOUNDARY_PAIR_ID, boundary.get("pair_id")),
        (PANORAMIC_BOUNDARY_ROLE, boundary.get("role")),
        (PANORAMIC_GATE_ID, gate.get("gate_id")),
        (PANORAMIC_GATE_DISPOSITION, gate.get("disposition")),
    ]
    return {k: str(v) for k, v in pairs if v is not None and str(v) != ""}


def attach_to_span(span: Any, ev: Mapping[str, Any]) -> None:
    if span is None:
        return
    attrs = span_attributes(ev)
    if hasattr(span, "set_attributes"):
        span.set_attributes(attrs)
    if hasattr(span, "add_event"):
        span.add_event(f"panoramic.{ev.get('checkpoint_id', 'event')}", attrs)
