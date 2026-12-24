"""Thin Python adapters for Panoramic View Labs."""

from .context import (
    Carrier,
    current_carrier,
    extract_headers,
    from_env,
    gate,
    inject_headers,
    subprocess_env,
    with_carrier,
    with_run,
)
from .event import (
    PANORAMIC_EVENT_SCHEMA_V1,
    JsonlSink,
    NopSink,
    ValidationError,
    build_event,
    metric_labels,
    sink_from_env,
    validate_event,
)
from .otel import attach_to_span, extract_otel_context, span_attributes
from .narrative import NarrativeContract, evaluate_narrative_tension
from .semconv import METRIC_SAFE_ATTRIBUTES

__all__ = [
    "Carrier",
    "JsonlSink",
    "METRIC_SAFE_ATTRIBUTES",
    "NarrativeContract",
    "NopSink",
    "PANORAMIC_EVENT_SCHEMA_V1",
    "ValidationError",
    "attach_to_span",
    "build_event",
    "current_carrier",
    "evaluate_narrative_tension",
    "extract_headers",
    "extract_otel_context",
    "from_env",
    "gate",
    "inject_headers",
    "metric_labels",
    "sink_from_env",
    "span_attributes",
    "subprocess_env",
    "validate_event",
    "with_carrier",
    "with_run",
]
