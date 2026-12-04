# ADR-004 · RL observation and action space

**Status** — Accepted within the reviewed EP-014 implementation scope.

## Context and decision

The delivered simulator provides static, directional routes, per-destination FIFO queues, CPU reservation snapshots, and read-only admission candidates at task arrival. The version 1 model interface uses a 24-element float32 state and a nine-element binary action mask in a Gymnasium Dict. The DQN concatenates them into 33 inputs.

| Index | State feature | Default divisor or encoding |
| ---: | --- | --- |
| 0 | Input size | 1,300 bits |
| 1 | Output size | 433 bits |
| 2 | Compute demand | 680 cycles |
| 3 | Task priority | 1 |
| 4 | Deadline slack, deadline minus decision time | 12 s |
| 5–7 | Local free CPU, nominal CPU, FIFO depth | Free / nominal, 900 cycles/s, 32 tasks |
| 8–10 | Edge free CPU, nominal CPU, FIFO depth | Same units and scales as Local |
| 11–13 | Cloud free CPU, nominal CPU, FIFO depth | Same units and scales as Local |
| 14–18 | Edge upload rate, upload propagation, download rate, download propagation, connectivity | 950 bits/s, 0.75 s, 950 bits/s, 0.75 s, 0 or 1 |
| 19–23 | Cloud upload rate, upload propagation, download rate, download propagation, connectivity | Same units and scales as Edge |

Continuous values are divided by a fixed positive scale and clipped to [0, 1]. Free CPU is divided by nominal CPU. The defaults come from the configured synthetic workload and link ranges, including a 32-entry queue scale for the reference run. Scales can be overridden before training and are stored in the checkpoint. A missing candidate instance contributes zeros to its resource and route fields.

The integer action is `3 * kind + tier`, with kinds Local, Edge, Cloud and tiers Low, Medium, High at 25%, 50%, and 75% of nominal CPU. For each kind, use the first configured instance having at least one hard-valid tier for this task. The Local candidate can only be the task's origin. The mask includes exactly the valid tiers for those selected instances. A route or intrinsic timing can fail admission. CPU contention and projected lateness leave queueable actions eligible. The pipeline validates the proposal again when it processes the arrival. All-zero masks force an explicit no-proposal rejection through shared admission.

## Changes from the initial proposal

The original 20 features included battery and packet loss, which the simulator does not model. Directional rate and propagation replace aggregate bandwidth and round-trip fields. Nominal CPU and FIFO depth supplement the instantaneous free fraction. FIFO depth counts waiting entries, with uploads and running work excluded. The Medium-tier reference wait estimator and prediction-error study are deferred. The simulator's existing delivery estimates remain available to the deterministic earliest-delivery baseline.

The agent sees aggregate state for one candidate per kind, with no future arrivals or outcomes. Queue depth and free CPU omit the ordered job demands, future release times, and in-flight transfer details that influence execution. This is a partially observable interface. An expanded per-instance action space or a versioned observation with more execution state could improve decisions and would change the model interface.

## Validation

Tests cover the feature shape and bounds, directional features, ordered candidate resolution, all nine action mappings, missing routes, timing under contention, and replay under a fixed seed. See the [arrival and reward contract](ADR-010-rl-environment-reward.md) and [DQN contract](ADR-011-dqn-training-evaluation.md).
