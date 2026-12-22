# panoramic-py

Thin Python 3.11+ package (`panoramic-view`) for **Panoramic View Labs** with zero mandatory runtime dependencies.

## Features

- `panoramic_view.semconv` — generated `panoramic.*` constants and `METRIC_SAFE_ATTRIBUTES` from [`Panoramic-View-Labs/spec`](https://github.com/Panoramic-View-Labs/spec).
- `with_run(...)` & `gate(...)` — `contextvars`-backed identity propagation across sync and `asyncio` execution.
- `subprocess_env()` — exports `PANORAMIC_*` and `TRACEPARENT` for child CLI/tool invocations.
- `JsonlSink` / `sink_from_env()` — validates and appends `panoramic.event.v1` lines to `PANORAMIC_SINK` or `ZDOTS_APP_LOG`.
- Duck-typed OTel span bridge (`extract_otel_context`, `attach_to_span`).

## Verification

```sh
python3 -m unittest discover -s tests -v
```
