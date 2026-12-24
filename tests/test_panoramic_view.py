import asyncio
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from panoramic_view import (  # noqa: E402
    Carrier,
    JsonlSink,
    NarrativeContract,
    ValidationError,
    build_event,
    current_carrier,
    evaluate_narrative_tension,
    extract_headers,
    from_env,
    gate,
    inject_headers,
    metric_labels,
    subprocess_env,
    validate_event,
    with_run,
)
from panoramic_view.semconv import (  # noqa: E402
    PANORAMIC_COHORT,
    PANORAMIC_JOURNEY_ID,
    PANORAMIC_RUN_ID,
    PANORAMIC_WORKFLOW_ID,
)


class PanoramicPyTests(unittest.TestCase):
    def test_event_validation_and_metric_cardinality_guard(self) -> None:
        ev = build_event(
            journey_id="j-1",
            run_id="r-1",
            correlation_id="c-1",
            workflow_id="ingest",
            flow_id="ingest.v1",
            cohort="operational",
            checkpoint_id="transcribe",
            outcome="ok",
            service={"name": "ztranscribe-py"},
        )
        validate_event(ev)
        labels = metric_labels(ev)
        self.assertEqual(labels[PANORAMIC_WORKFLOW_ID], "ingest")
        self.assertEqual(labels[PANORAMIC_COHORT], "operational")
        self.assertNotIn(PANORAMIC_JOURNEY_ID, labels)
        self.assertNotIn(PANORAMIC_RUN_ID, labels)

        with self.assertRaises(ValidationError):
            validate_event(build_event(**{**ev, "cohort": "invalid"}))

    def test_contextvars_async_and_subprocess_env(self) -> None:
        async def run_async() -> None:
            with with_run(
                journey_id="j-async",
                run_id="r-async",
                workflow_id="ml",
                flow_id="ml.v1",
                cohort="control",
                traceparent="00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01",
            ):
                await asyncio.sleep(0)
                self.assertEqual(current_carrier().journey_id, "j-async")
                env = subprocess_env({"PATH": "/usr/bin"})
                self.assertEqual(from_env(env).journey_id, "j-async")
                self.assertEqual(from_env(env).cohort, "control")

        asyncio.run(run_async())
        self.assertIsNone(current_carrier().journey_id)

        c = Carrier(journey_id="j-hdr", run_id="r-hdr", cohort="operational")
        self.assertEqual(extract_headers(inject_headers(c)).journey_id, "j-hdr")

    def test_gate_jsonl_sink_and_spec_schema(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "nested" / "panoramic.jsonl"
            sink = JsonlSink(log_path)
            with with_run(
                journey_id="j-gate",
                run_id="r-gate",
                workflow_id="pipeline",
                flow_id="pipeline.v1",
                cohort="operational",
            ):
                with gate("confidence_gate", service_name="py-worker", sink=sink, owner="ml"):
                    pass

            lines = log_path.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 1)
            payload = json.loads(lines[0])
            self.assertEqual(payload["gate"]["gate_id"], "confidence_gate")
            self.assertEqual(payload["boundary"]["role"], "gate")

            spec_dir = Path(__file__).resolve().parents[2] / "spec"
            schema_path = spec_dir / "schemas" / "panoramic.event.v1.schema.json"
            if schema_path.exists():
                res = subprocess.run(
                    [
                        "uv",
                        "run",
                        "--project",
                        str(spec_dir),
                        "--quiet",
                        "python",
                        "-c",
                        (
                            "import json,sys,jsonschema; "
                            "s=json.load(open(sys.argv[1])); "
                            "jsonschema.Draft202012Validator(s, format_checker=jsonschema.FormatChecker())"
                            ".validate(json.loads(sys.stdin.read()))"
                        ),
                        str(schema_path),
                    ],
                    input=lines[0],
                    text=True,
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(res.returncode, 0, res.stderr)

    def test_interrupt_role_and_narrative_tension(self) -> None:
        ev = build_event(
            journey_id="j-int",
            run_id="r-int",
            workflow_id="media",
            flow_id="media.v1",
            cohort="control",
            checkpoint_id="boundary.dead_man_timeout",
            outcome="failed",
            boundary={"pair_id": "pair-hang", "role": "interrupt"},
            service={"name": "sweeper"},
        )
        validate_event(ev)
        contract = NarrativeContract(
            stated_purpose="Transcribe and publish assets.",
            promise="Close every pair cleanly.",
            assumptions=("NVMe workspace has headroom.",),
            acceptable_interrupts=("timeout",),
        )
        res = evaluate_narrative_tension(contract, [ev])
        self.assertEqual(res["tension"], "broken_promise")
        self.assertEqual(res["assumptions"], ["NVMe workspace has headroom."])


if __name__ == "__main__":
    unittest.main()
