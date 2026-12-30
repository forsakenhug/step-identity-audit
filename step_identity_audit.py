"""Find short-name collisions before grouping or deduplicating test metrics."""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path


class InputError(ValueError):
    pass


def _field(row, name, line, *, optional=False):
    value = row.get(name)
    if value is None and optional:
        return None
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"line {line}: {name} must be a nonempty string")
    return value


def audit(records):
    """Require exact identities, return deterministic collision groups and counts.

    Timing risk is an identity collision, not a measurement of elapsed time.
    Pareto grouping uses scope (part, station, name, measurement) and only reports
    groups containing failures, preserving the upstream missing-scope bucket.
    """
    timing = defaultdict(set)
    measurements = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    rows = 0
    for line, row in records:
        if not isinstance(row, dict):
            raise InputError(f"line {line}: expected a JSON object")
        run = _field(row, "run_id", line)
        name = _field(row, "step_name", line)
        path = _field(row, "step_path", line)
        rows += 1
        timing[(run, name)].add(path)
        measurement = _field(row, "measurement_name", line, optional=True)
        if measurement is not None:
            outcome = _field(row, "measurement_outcome", line)
            if outcome not in ("passed", "failed", "skipped", "errored", "not_run", "aborted", "unknown"):
                raise InputError(f"line {line}: unsupported measurement_outcome")
            part = _field(row, "uut_part_number", line, optional=True)
            station = _field(row, "station_hostname", line, optional=True)
            counts = measurements[(part or "unknown", station or "unknown", name, measurement)][path]
            counts[0] += 1
            counts[1] += outcome == "failed"
        elif row.get("measurement_outcome") is not None:
            raise InputError(f"line {line}: measurement_outcome requires measurement_name")
    if not rows:
        raise InputError("input has no records")
    timing_groups = [
        {"run_id": run, "step_name": name, "paths": sorted(paths),
         "distinct_paths": len(paths), "identities_at_risk": len(paths) - 1}
        for (run, name), paths in sorted(timing.items())
        if len(paths) > 1
    ]
    pareto_groups = [
        {"part": part, "station": station, "step_name": name, "measurement_name": measure,
         "paths": [{"step_path": path, "total_count": counts[0], "fail_count": counts[1]}
                   for path, counts in sorted(paths.items())]}
        for (part, station, name, measure), paths in sorted(measurements.items())
        if len(paths) > 1 and any(counts[1] for counts in paths.values())
    ]
    return {"rows": rows, "timing_identity_collisions": timing_groups,
            "failure_group_collisions": pareto_groups,
            "distinct_step_identities_at_risk": sum(g["identities_at_risk"] for g in timing_groups)}


def read_records(stream):
    for number, line in enumerate(stream, 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise InputError(f"line {number}: invalid JSON ({error.msg})") from error
        yield number, row


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="UTF-8 JSON Lines file, or - for stdin")
    args = parser.parse_args(argv)
    try:
        if args.input == "-":
            report = audit(read_records(sys.stdin))
        else:
            with Path(args.input).open(encoding="utf-8-sig") as source:
                report = audit(read_records(source))
    except (OSError, UnicodeError, InputError) as error:
        print(f"step-identity-audit: {error}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return int(bool(report["timing_identity_collisions"] or report["failure_group_collisions"]))


if __name__ == "__main__":
    raise SystemExit(main())
