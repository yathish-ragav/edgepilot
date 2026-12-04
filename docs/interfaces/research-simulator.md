# Research simulator and baseline comparisons

Run the included analytical scenario with Python 3.11 and the existing uv environment.

```sh
uv run --no-sync edgepilot run --scenario configs/scenarios/remote-demo.json \
  --output /tmp/edgepilot-remote.json
```

Scenario v2 uses the `schema_version`, `scenario_id`, `destinations`, `links`, and `tasks` fields shown in the [remote demo](../../configs/scenarios/remote-demo.json). Each explicitly assigned task includes a destination identity and a tier. For a policy-driven scenario, omit those two fields from every task and pass `--policy` with one of `local-only`, `edge-only`, `cloud-only`, or `earliest-delivery`. An absent remote route produces a recorded rejection. Result files include the effective scenario and per-task stage timestamps, deadline result, assignment, and any rejection reason.

Run the EP-013 experiment matrix from the Git source checkout.

```sh
mkdir -p /tmp/edgepilot-ep013
for workload in compute-heavy communication-heavy latency-sensitive mixed; do
  for conditions in balanced constrained; do
    uv run --no-sync edgepilot compare --workload "$workload" --conditions "$conditions" \
      --seeds 11 29 47 --tasks 48 \
      --output "/tmp/edgepilot-ep013/${workload}-${conditions}.json" || exit
  done
done
```

Each JSON file contains 12 runs, one per seed and policy. Each run stores the effective scenario, workload profile and seed, policy configuration, Python version, full revision, checkout dirty status, digest of the simulator Python files, task and resource snapshots, and metrics. Compare runs with matching scenario and seed. To replay one run, extract its `scenario` object to a file and pass its `policy.name` to `edgepilot run --policy`.

The generator varies CPU cycles, payload bits, deadline budgets, origin devices, and arrival intervals with a private seeded random generator. Mixed workloads draw a profile per task. Balanced and constrained configurations vary CPU capacity, directional network rates, and propagation delays together. The resulting comparisons describe these synthetic configurations and seeds. The network model uses independent transfer durations, and the comparison combines destination and CPU-tier choices.

Metric populations and the numerical boundary are described in [ADR-008](../decisions/ADR-008-research-metrics.md) and [ADR-007](../decisions/ADR-007-research-scenarios.md). The local v1 format is documented in [Local simulator formats](local-simulator.md).
