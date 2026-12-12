import importlib.util
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import time
import unittest


spec = importlib.util.spec_from_file_location("recorder", Path(__file__).with_name("recorder.py"))
recorder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recorder)


def sample(runnable=0, blocked=0, load=0, cpu=0, io=0, memory=0):
    return {"runnable_excluding_recorder": runnable, "blocked": blocked,
            "load": [load, 0, 0], "pressure": {
                "cpu": {"interval_percent": cpu}, "io": {"interval_percent": io},
                "memory": {"interval_percent": memory}}}


class RecorderTests(unittest.TestCase):
    def test_early_queue_trigger_does_not_wait_for_load_average(self):
        trigger = recorder.Triggers(2)
        self.assertEqual(trigger.check(sample(runnable=3)), [])
        self.assertIn("runnable_tasks_above_cpu_count", trigger.check(sample(runnable=3)))
        self.assertEqual(trigger.check(sample(runnable=1)), [])
        self.assertEqual(trigger.check(sample(runnable=3)), [])

    def test_blocked_and_pressure_triggers_are_immediate(self):
        trigger = recorder.Triggers(2)
        self.assertIn("blocked_tasks", trigger.check(sample(blocked=1)))
        self.assertIn("cpu_pressure", trigger.check(sample(cpu=20)))
        self.assertIn("io_pressure", trigger.check(sample(io=5)))
        self.assertIn("memory_pressure", trigger.check(sample(memory=2)))
        self.assertIn("load_average_fallback", trigger.check(sample(load=2.1)))

    def test_retention_leaves_unrelated_files_and_bounds_age_and_size(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            old = root / "capture-old.jsonl"
            old.write_text("x" * 10)
            os.utime(old, (time.time() - 8 * 86400,) * 2)
            first = root / "capture-first.jsonl"
            first.write_text("x" * 10)
            os.utime(first, (time.time() - 100,) * 2)
            latest = root / "capture-latest.jsonl"
            latest.write_text("x" * 10)
            unrelated = root / "keep.txt"
            unrelated.write_text("keep")
            recorder.prune(root, 10)
            self.assertFalse(old.exists())
            self.assertFalse(first.exists())
            self.assertTrue(latest.exists())
            self.assertEqual(unrelated.read_text(), "keep")

    def test_capture_preserves_pre_event_evidence_and_has_bounded_extension(self):
        with tempfile.TemporaryDirectory() as temp:
            capture = recorder.Capture(Path(temp), {"utc": "test", "monotonic": 100},
                                       ["manual_test"], [{"utc": "before"}], 2)
            self.assertEqual(capture.deadline, 130)
            self.assertEqual(recorder.extension_deadline(100, 215), 220)
            self.assertFalse(capture.write({"too_big": "x" * capture.LIMIT}))
            capture.close("test_complete")
            records = [json.loads(line) for line in capture.path.read_text().splitlines()]
            self.assertEqual(records[0]["triggers"], ["manual_test"])
            self.assertEqual(records[1]["type"], "before")
            self.assertEqual(records[-1]["type"], "end")

    def test_live_process_sampling_records_identity_not_arguments(self):
        collector = recorder.ProcessSampler()
        collector.sample()
        result = collector.sample(detailed=True)
        self.assertGreater(result["process_count"], 0)
        for process in result["processes"]:
            self.assertIn("start_ticks", process)
            self.assertNotIn("cmdline", process)
            self.assertNotIn("environ", process)

    def test_summary_can_read_an_incomplete_capture(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "capture-test.jsonl"
            path.write_text('{"type":"header","utc":"test","triggers":["manual_test"]}\n{"partial":')
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                recorder.summarize(Path(temp), "latest")
            result = json.loads(output.getvalue())
            self.assertEqual(result["incomplete_lines_skipped"], 1)
            self.assertEqual(result["triggers"], ["manual_test"])


if __name__ == "__main__":
    unittest.main()
