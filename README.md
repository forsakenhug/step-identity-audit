# Step Identity Audit

Read-only JSON Lines preflight for nested test runs. Two calls can both contain a step named "rail_5v" but have distinct paths such as "cold/rail_5v" and "warm/rail_5v". Grouping by name can combine failures; deduplicating by run and name can drop step durations.

## Run

Python 3.10 or later, standard library only:

    python step_identity_audit.py examples/collision.jsonl
    python step_identity_audit.py examples/clean.jsonl
    python -m unittest -v

Pass "-" to read JSON Lines from stdin. Exit 0 means no identity collisions found in the supplied rows, 1 means collisions, 2 means invalid or unreadable input. Files are never changed. Rows with incomplete identity are rejected rather than guessed.

Each row is an object with nonempty string fields "run_id", "step_name", "step_path".
Optional "measurement_name" plus "measurement_outcome" add failure grouping; optional
"uut_part_number" and "station_hostname" scope those groups. Missing/null scope
maps to "unknown", matching the tested SQL query. Names and paths are compared
exactly, not normalized or split. Repeated observations of the same step path
do not create extra path identities.

Two reports:

- "timing_identity_collisions": multiple paths in the same run with the same short name. "distinct_step_identities_at_risk" counts the potential identities lost by collapsing them to one, not measured duration loss.
- "failure_group_collisions": multiple paths in a part/station/short-name/measurement group containing a failure, with total and failed observations for each path. All-pass groups are omitted.

This is an audit of preselected, exported or synthetic measurement rows. It does not connect to TesterKit, run tests or instruments, read a daemon's internal storage, infer missing paths, validate timestamps, calculate timing statistics or decide how retries and repeated vectors should be identified. The input may contain private test data; run locally and consider the output sensitive since it includes group IDs and paths.

## Real case

[TesterKit #397](https://github.com/pragmatest-dev/testerkit/issues/397)
describes two nested calls, "cold" and "warm". Isolated pure timing functions from main
[dffcab7](https://github.com/pragmatest-dev/testerkit/commit/dffcab7678fee852749de252ab3af8351b719be3)
were checked in CPython 3.14.10 on Windows with synthetic rows. Two paths taking one and ten seconds
returned count=1/max=1; passing the path in the grouping key preserved count=2/max=10.
The exact measurement grouping SQL from the same revision was exercised against a transient SQLite database
(stand-in, not DuckDB or the full API), showing one row versus two with path grouping.
Five fixture sets also covered identical-path duplicates, separate runs, distinct names and distinct measurements.

The original package, UI, hardware, backend and CLI were not executed. This utility is not an upstream patch.
18 standalone tests include two CLI exit controls, malformed inputs, repeated rows, grouping scope,
passed-only measurements and mixed outcomes. Prepared and tested with AI assistance.

MIT license.
