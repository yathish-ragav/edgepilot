# ADR-006 — Deterministic network communication model

- **Status** — Accepted for the standalone network model.
- **Decision owner** — EdgePilot project owner (EP-011C).
- **Related decisions** — [ADR-001](ADR-001-simulation-model.md), [ADR-005](ADR-005-task-execution-pipeline.md).

## Context

EdgePilot needs reproducible upload and download durations for controlled comparisons. A static model with independent transfer rates isolates configured path costs. A shared-capacity or packet-level model would require additional assumptions about contention, traffic, and resource coordination.

## Decision

Configure static logical bidirectional links with canonical identity `(origin device ID, remote DestinationInstance)`. The origin ID must identify a configured local device. The remote instance must be a configured edge or cloud destination. Reuse the existing `DestinationInstance` and `ExecutionDestination` types. Reject unknown endpoints, local remote endpoints, and duplicate link identities. Preserve configuration order in read-only snapshots.

Link presence means reachable and link absence means unreachable. Both upload and download must be configured, each with a finite positive rate in bits/s and a finite nonnegative one-way propagation delay in seconds. Cloud links model configured end-to-end paths with no implicit intermediate hops.

For either direction, `duration_s = payload_bits / rate_bits_per_s + propagation_delay_s`. Payloads must be finite and nonnegative. A configured route is required even for zero payload. Zero payload incurs the configured propagation delay and yields zero duration when propagation is zero.

Each concurrent transfer receives its configured rate independently. The rates impose no shared capacity limit. The standalone model calculates durations without tracking transfers or reserving resources.

## Numerical contract

Normalize numeric inputs to binary64 and reject booleans, invalid types, conversion overflow, and non-finite inputs or arithmetic results. Reject positive-payload division that rounds to zero. Accept ordinary representable rounding, including a positive serialization contribution rounding away when added to a much larger propagation delay.

Timestamp and deadline comparisons use no epsilon. A positive-duration event must advance the representable simulation clock. For example, with `start_s = 2**53` and `duration_s = 1.0`, their binary64 sum equals the start, so the future pipeline must detect that it cannot place an advancing event. Event placement and inline lifecycle handling belong to that future pipeline. This decision grants approval for duration calculation and route lookup only. Remote lifecycle, feasibility policy, action masking, cancellation, and event-token behavior require separate approval.

The network API receives Python integers and floats. It validates values at that boundary and cannot recover precision lost during upstream parsing, including a positive source value already rounded to zero. A future scenario parser owns validation of source values before lossy normalization under a separately approved numerical contract. Scenario timestamp normalization remains open under [QA-009-03](../development/project-status.md#outstanding-technical-debt).

## Consequences and limitations

The model supports reproducible sensitivity tests against configured path delays and rates. Its independent rates allow implied aggregate traffic to grow with transfer count. It cannot estimate realistic aggregate throughput, congestion, or contention-driven latency. Analytical fixtures are synthetic mathematical checks.

Deferred capabilities include shared bandwidth and network contention, network queues, packet loss and retransmission, mobility and outages, time-varying network conditions, and network energy accounting.

## Validation

Verify directional timings, endpoint validation, absent routes, ordered immutable snapshots, repeated calculations, and binary64 edge cases with unit tests. Cases A, B, C, E, F, K, and L cover the applicable network calculations and validation. Case F verifies repeatable interleaved duration lookups. Concurrent transfer lifecycle behavior and remote-pipeline benchmarks require a separate implementation and verification.
