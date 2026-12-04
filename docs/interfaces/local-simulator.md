# Local simulator CLI and JSON formats

```sh
uv run edgepilot --help
uv run edgepilot run --scenario configs/scenarios/local-demo.json
mkdir -p results
uv run edgepilot run --scenario configs/scenarios/local-demo.json --output results/local-demo.json
```

Exit code 0 indicates success. Input, simulation, and export errors use exit code 1 and write a diagnostic to stderr without printing a success summary. Argument usage errors use exit code 2. The output parent must exist. Report publication uses a temporary file in that directory and replaces the target after the complete JSON has been written and closed.

## Scenario schema version 1

The input is a UTF-8 JSON object with four required fields.

| Field | Meaning |
| --- | --- |
| `schema_version` | Integer `1`. |
| `scenario_id` | Nonblank string identifying the scenario. |
| `devices` | Ordered array of objects with `destination` and `nominal_cpu_cycles_per_s`. |
| `tasks` | Ordered array of explicitly assigned tasks. |

Each destination object has `kind` set to `"local"` and a nonblank `instance_id`. Device IDs must be unique. Nominal capacity must be a finite positive number of cycles per second with a representable quarter, as validated by the CPU Resource Manager.

Each task object has the following required fields.

| Fields | Meaning |
| --- | --- |
| `task_id`, `device_id` | Nonblank strings. Task IDs must be unique. |
| `input_data_bits`, `output_data_bits` | Nonnegative sizes in bits. |
| `required_cpu_cycles` | Positive compute demand in cycles. |
| `priority` | Nonnegative domain value. Dispatch follows FIFO. |
| `arrival_time_s`, `deadline_time_s` | Absolute virtual seconds. Arrival is nonnegative and deadline is strictly later than arrival. |
| `destination` | A configured local destination whose `instance_id` matches `device_id`. |
| `tier` | `"low"`, `"medium"`, or `"high"` for 25%, 50%, or 75% of nominal capacity. |

Validation rejects missing and unknown fields, duplicate object keys, invalid types and ranges, booleans in numeric fields, non-finite numbers, and nonzero JSON numbers that underflow to zero. Integer-valued timestamps must be exactly representable in binary64. Fractional timestamps use the legacy floating-point normalization. For remote scenarios and stricter fractional timestamp validation, see the [research simulator format](research-simulator.md). Compute timings that cannot be represented at dispatch fail through the pipeline. Task order breaks arrival ties. Device order controls per-phase dispatch and final resource order. Empty task arrays are valid, including with zero devices. Empty runs have zero counts, undefined timing and rates, and idle snapshots for any configured devices. Explicit inputs involve no randomness.

## Result schema version 1

| Field | Value |
| --- | --- |
| `schema_version` | Integer result schema version `1`. |
| `scenario` | Validated input in scenario v1 shape with its own `schema_version` and `scenario_id`. |
| `tasks` | Execution snapshots in submission order. |
| `metrics` | Aggregates defined below. |
| `resources` | Final resource snapshots in configured device order. |

Each task snapshot has an `assignment` with `task` (the eight domain fields, including arrival and deadline), `destination`, and `tier`. Snapshot fields are `status`, `deadline_outcome`, `compute_queue_entry_time_s`, `execution_start_time_s`, `terminal_time_s`, `reservation_id`, `allocated_cpu_cycles_per_s`, and `failure_reason`. Status and deadline outcome are lowercase strings such as `"completed"` and `"missed"`. Unavailable values are JSON `null`. The recorded reservation ID identifies the historical grant. Each resource snapshot has `destination`, `nominal_cpu_cycles_per_s`, `allocated_cpu_cycles_per_s`, and `available_cpu_cycles_per_s`.

The JSON contains deterministic input and result data. Undefined metrics serialize to `null`. Console display uses six significant digits and JSON retains the calculated numeric values.

## Metric definitions

| Field | Population and calculation |
| --- | --- |
| `submitted_tasks` | All execution records. |
| `completed_tasks`, `expired_tasks` | Counts by status. Late completions count as completed. |
| `on_time_completions` | Completed records with deadline outcome `met`. |
| `deadline_misses` | All `missed` outcomes irrespective of execution status. |
| `completion_rate`, `on_time_completion_rate`, `deadline_miss_rate` | The corresponding count divided by submitted tasks, expressed as a fraction. |
| `mean_completion_latency_s`, `p95_completion_latency_s` | Terminal minus arrival time for completed records with a terminal timestamp, including late completions. P95 sorts the samples and takes the one-based rank ceil(0.95 × n). A single sample is its own mean and P95. |
| `mean_queue_wait_s` | Execution start minus compute queue entry for started records with both timestamps, including tasks that started immediately. |
| `mean_execution_duration_s` | Terminal minus execution start for completed records with both timestamps. |
| `makespan_s` | Latest recorded terminal timestamp minus earliest submission arrival timestamp. Expiration timestamps participate. |
| `throughput_tasks_per_s` | Completed count divided by makespan in seconds. |

Empty populations, an absent terminal timestamp for the entire run, and zero denominators produce Python `None` for the affected metrics. A rate with a nonempty denominator can be zero. The aggregator uses the supplied timestamps and deadline outcomes and rejects non-finite metrics.

## Demonstration workload

Both devices have a synthetic capacity of 100 cycles/s. All four tasks arrive at time 0. Device A runs its medium task at 50 cycles/s from 0 to 4, meeting its deadline exactly. The high-tier head requests 75 cycles/s and expires at 2. Its low-tier successor requests the 25 cycles/s that fit while the medium task is running, but FIFO holds it until the head expires. It runs from 2 to 4, passing its deadline at 3. Device B runs its high-tier task at 75 cycles/s from 0 to 2 alongside device A.

| Metric | Hand calculation | Observed CLI |
| --- | --- | --- |
| Submitted / completed / expired | 4 / 3 / 1 | 4 / 3 / 1 |
| On-time completions / deadline misses | 2 / 2 | 2 / 2 |
| Completion / on-time / miss rates | 3/4 / 2/4 / 2/4 | 0.75 / 0.5 / 0.5 |
| Mean / P95 completion latency | (4 + 4 + 2)/3 s / 4 s | 3.33333 s / 4 s |
| Mean queue wait | (0 + 2 + 0)/3 s | 0.666667 s |
| Mean execution duration | (4 + 2 + 2)/3 s | 2.66667 s |
| Makespan / throughput | 4 − 0 s / 3/4 tasks/s | 4 s / 0.75 tasks/s |

Both devices finish with 100 cycles/s available and zero allocated. These are synthetic simulation results.

## Python interfaces

- `edgepilot.interfaces.scenario_json.load_scenario(path)` and `parse_scenario(source)` produce an immutable `LocalScenario`. Use these to validate inputs before calling the runner.
- `edgepilot.simulation.scenario.run_scenario(scenario)` returns an immutable `SimulationResult` with the scenario, terminal task snapshots, resource snapshots, and metrics. Each call constructs fresh pipeline state.
- `edgepilot.evaluation.metrics.aggregate_metrics(records)` returns immutable `SimulationMetrics` from task snapshots without mutating them.
- `edgepilot.interfaces.result_json.serialize_result(result)` and `write_result(path, result)` encode the versioned result and publish it to a file.
