# ADR-012 · Analytical energy accounting

**Status** — Accepted by the project owner within the reviewed EP-015 scope of synthetic active-stage energy accounting for evaluation.

## Context

The simulator records when uploads, CPU reservations, and downloads start and end in virtual seconds. Research comparisons need an attributable energy measure in joules. The simulator has synthetic CPU rates and static network links. Its execution records support active-stage accounting with configurable reference power.

## Accepted model

For an allocation tier with fraction `f`, compute power is `f × P_nominal` and compute energy is `f × P_nominal × (compute_end − compute_start)`. Low, Medium, and High use fractions 0.25, 0.50, and 0.75. Concurrent reservations contribute independently up to the nominal compute power because their allocation fractions sum to at most one. At a fixed destination, compute energy per cycle is constant across tiers. Tier changes can affect whether a task starts, whether it meets its deadline, and the contention experienced by other tasks.

Upload energy is `P_tx × (upload_end − upload_start)`. Download energy is `P_rx × (download_end − download_start)`. Both use the active transfer interval, which includes serialization and propagation. This convention treats the device as engaged from modeled transfer start until delivery or cancellation. The snapshot exposes this interval directly and avoids inferring radio state during the transfer. A serialization-only convention would require recovering the serialization boundary for canceled uploads and would represent a different device activity assumption.

For an upload canceled at expiry, use the terminal timestamp as its end. For expiry after upload, use the actual upload completion timestamp. Charge full observed compute and download intervals for late completions. A stage with no start or with zero duration contributes zero. Admission, queueing, and idle time contribute zero. Mobile energy is local compute plus upload and download. Remote energy is edge and cloud compute. Total attributable energy adds mobile and remote energy once. Independent overlapping transfers contribute per transfer under the static link model.

| Parameter | Synthetic reference value (W) |
| --- | ---: |
| Local nominal compute | 3.0 |
| Edge nominal compute | 18.0 |
| Cloud nominal compute | 40.0 |
| Mobile upload | 1.2 |
| Mobile download | 0.8 |

Power values are finite and nonnegative. EP-015 records all five values in the frozen protocol. This model excludes remote radio, network equipment, idle infrastructure and device power, and platform effects such as DVFS, radio tails, and shared-link contention. The values are synthetic and carry no implication about measured hardware power or savings.

## Metric contract and consequences

The study exports total attributable energy and its stage breakdown. Energy per submitted, completed, or on-time completed task uses **all attributable energy** divided by the indicated count, so each ratio includes the costs of unsuccessful work. A zero count yields JSON `null`. The study reuses the existing research CPU and admission metrics, with definitions in the [EP-015 methodology](../development/ep-015-research-results.md). The study has its own schema and embeds the existing v2 simulator results. Energy stays outside the accepted DQN reward.

A future empirically calibrated extension would need measured load curves, explicit radio and idle-state boundaries, and a rule for attributing shared energy. Per-task accounting here can evaluate policy differences under a reproducible synthetic power model.

## Validation

Integration cases run hand-calculated local, edge, and cloud assignments and verify late delivery, mid-upload expiry, expiry at upload completion, queue expiry, zero-duration transfers, rejection, invalid powers, and undefined denominators. Test fixtures also verify the equal compute energy of different tiers at the same destination.
