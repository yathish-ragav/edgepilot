# ADR-007 — Research scenario and result formats

- **Status** — Proposed for owner review. Implements the scenario and provenance requirements authorized in EP-013.

## Context

Scenario v1 couples each task to a local device. Comparisons need ordered multi-destination scenarios, static directional links, and a workload that can be replayed independently of policy. Extending v1 in place would change its established input and output formats.

## Decision

- Scenario v2 has ordered `destinations`, `links`, and `tasks` arrays. Destinations use ADR-002 identities. Links use ADR-006 identities and directional parameters. Task units and deadlines follow ADR-001. Each nonempty scenario uses either explicit assignments throughout or policy-selected assignments throughout.
- Decode source JSON numbers before normalization. Integer-valued timestamps must be exactly representable in binary64, including values written with decimal points or exponents. Fractional v2 timestamps must survive conversion through the shortest round-trip decimal representation. Normal decimals such as 0.1 remain usable. Reject nonzero values that underflow to zero and any non-finite field.
- Retain v1 format and CLI output. Share strict string input validation and the integer-valued timestamp check with v1. Legacy fractional timestamp normalization remains available for v1 inputs.
- Emit v2 snapshots, metrics, and final CPU pool state. Record the effective scenario, seed, policy configuration, Git revision, dirty status, simulator Python source digest, and Python version per comparison run. Capture provenance from the source checkout before publication. Replaying a dirty run against its exact implementation also requires retaining that source.
- Generate each seeded scenario once and reuse its immutable tasks, capacities, and links for every policy. The generator uses an isolated Python random generator, independent of policy and the event engine.

## Consequences and validation

V1 output keeps its reference SHA-256. A documented v2 fixture exercises explicit local, edge, and cloud assignments. CLI tests check paired scenario equality, deterministic exports, and replay of an extracted scenario. Decimal and integer precision failures are covered at the parser boundary. The comparison command requires a Git source checkout for provenance.

See [research simulator usage](../interfaces/research-simulator.md).
