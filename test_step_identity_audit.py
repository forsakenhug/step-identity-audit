import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from step_identity_audit import audit, read_records, InputError


def row(path, name="rail", run="r1", measure=None, outcome="failed", part="p", station="s"):
    data = dict(run_id=run, step_name=name, step_path=path)
    if measure is not None:
        data.update(measurement_name=measure, measurement_outcome=outcome,
                    uut_part_number=part, station_hostname=station)
    return data


def check(*rows):
    return audit(enumerate(rows, 1))


class AuditTests(unittest.TestCase):
    def test_original_collision(self):
        result = check(row("cold/rail", measure="v"), row("warm/rail", measure="v"))
        self.assertEqual(result["distinct_step_identities_at_risk"], 1)
        self.assertEqual(len(result["failure_group_collisions"]), 1)
        self.assertEqual(result["failure_group_collisions"][0]["paths"][1]["fail_count"], 1)

    def test_same_path_duplicate_measurement(self):
        result = check(row("cold/rail", measure="v"), row("cold/rail", measure="v"))
        self.assertEqual(result["distinct_step_identities_at_risk"], 0)
        self.assertFalse(result["failure_group_collisions"])

    def test_different_runs_path_collision_only_in_pareto(self):
        result = check(row("cold/rail", run="r1", measure="v"),
                       row("warm/rail", run="r2", measure="v"))
        self.assertFalse(result["timing_identity_collisions"])
        self.assertEqual(len(result["failure_group_collisions"]), 1)

    def test_different_scope(self):
        result = check(row("cold/rail", measure="v", part="p1"),
                       row("warm/rail", measure="v", part="p2"))
        self.assertFalse(result["failure_group_collisions"])
        self.assertEqual(len(result["timing_identity_collisions"]), 1)

    def test_passed_rows_only(self):
        result = check(row("cold/rail", measure="v", outcome="passed"),
                       row("warm/rail", measure="v", outcome="passed"))
        self.assertFalse(result["failure_group_collisions"])

    def test_passed_and_failed_merge(self):
        result = check(row("cold/rail", measure="v", outcome="passed"),
                       row("warm/rail", measure="v", outcome="failed"))
        self.assertEqual([p["fail_count"] for p in result["failure_group_collisions"][0]["paths"]], [0, 1])

    def test_different_measurements(self):
        result = check(row("cold/rail", measure="v"), row("warm/rail", measure="a"))
        self.assertFalse(result["failure_group_collisions"])

    def test_different_short_names(self):
        result = check(row("cold/rail", "rail"), row("warm/source", "source"))
        self.assertEqual(result["distinct_step_identities_at_risk"], 0)

    def test_three_paths_and_duplicate(self):
        result = check(row("a"), row("c"), row("b"), row("b"))
        self.assertEqual(result["distinct_step_identities_at_risk"], 2)
        self.assertEqual(result["timing_identity_collisions"][0]["paths"], ["a", "b", "c"])

    def test_unicode_and_case(self):
        result = check(row("É/rail"), row("é/rail"))
        self.assertEqual(result["distinct_step_identities_at_risk"], 1)

    def test_missing_path(self):
        with self.assertRaisesRegex(InputError, "step_path"):
            check({"run_id":"r","step_name":"s"})

    def test_missing_run(self):
        with self.assertRaisesRegex(InputError, "run_id"):
            check({"step_name":"s","step_path":"a/s"})

    def test_schema_error(self):
        with self.assertRaisesRegex(InputError, "JSON object"):
            check([])

    def test_no_rows(self):
        with self.assertRaisesRegex(InputError, "no records"):
            check()

    def test_json_line_error(self):
        with self.assertRaisesRegex(InputError, "line 2"):
            audit(read_records(io.StringIO("\n{bad\n")))

    def test_unknown_scope_bucket(self):
        result = check(row("cold/rail", measure="v", part=None),
                       row("warm/rail", measure="v", part="unknown"))
        self.assertEqual(len(result["failure_group_collisions"]), 1)

    def test_cli_exit_and_no_write(self):
        script = Path(__file__).with_name("step_identity_audit.py")
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp) / "x.jsonl"
            for rows, expect in (([row("a"), row("b")], 1), ([row("a"), row("a")], 0)):
                payload = "\n".join(json.dumps(r) for r in rows).encode()
                file.write_bytes(payload)
                result = subprocess.run([sys.executable, str(script), str(file)], capture_output=True)
                self.assertEqual(result.returncode, expect, result.stderr.decode())
                self.assertEqual(file.read_bytes(), payload)
                json.loads(result.stdout)

    def test_cli_invalid_input(self):
        script = Path(__file__).with_name("step_identity_audit.py")
        result = subprocess.run([sys.executable, str(script), "-"], input=b'{"oops":3}\n', capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")


if __name__ == "__main__":
    unittest.main()
