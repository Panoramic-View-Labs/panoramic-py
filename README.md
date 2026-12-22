# panoramic-py

Thin Python 3.11+ package (`panoramic-view`) for **Panoramic View Labs**.

## Scope

- Zero mandatory heavy dependencies (`dataclasses` / `TypedDict`); optional `panoramic-view[otel]` extra for `opentelemetry-api` span bridging.
- `contextvars`-backed `with panoramic.run(...)` and `@panoramic.gate(...)` across sync and `asyncio` code.
- `panoramic.emit_boundary(...)` writing `panoramic.event.v1` JSONL / OTel span events.
- `panoramic.subprocess_env()` exporting `TRACEPARENT` and `PANORAMIC_*` environment variables for child CLI/binary invocations.
