# ADR-009 — Baseline policies and admission safety

- **Status** — Proposed for owner review. Implements the baseline and safety requirements authorized in EP-013. ADR-004 is Accepted within the reviewed EP-014 scope.

## Context

Comparison policies must see the same workload and follow the same execution lifecycle. Selecting a destination from a finished simulation would use information unavailable at task arrival.

## Decision

- Invoke a shared policy interface once in the arrival phase for each task. The observation contains the task, current virtual time, configured destination order, and admissible destination-tier candidates with projected delivery. Earlier same-timestamp events are visible under ADR-001.
- Validate action structure, configured destinations, matching local origin, remote route availability, and representable no-wait stage timing. Use the same action checks to construct candidates and validate proposals. CPU occupancy and predicted lateness do not disqualify an otherwise valid proposal.
- Local-only uses the task's originating device. Edge-only and Cloud-only use the first configured instance of their respective kind. All three request Medium. If the selected remote route is missing, the task is rejected with the proposed action and reason recorded. If no instance of the required kind exists, the policy proposes no action and admission records a rejection.
- Earliest predicted delivery compares absolute delivery timestamps using current reservations and release times, queued work, and known uploads that can precede the candidate at its destination. Use configured destination order, then Low, Medium, High to break ties. A candidate with a predicted timestamp ranks ahead of any candidate without one. If no valid candidate has a timestamp, the first valid candidate is proposed and the execution lifecycle determines its outcome.
- The shared arrival handler forwards admitted tasks to the existing local or remote execution path. The FIFO scheduler retains queue ownership and the resource manager retains reservation ownership. A denied proposal becomes a terminal rejection.

## Consequences and validation

The heuristic is greedy and estimates can diverge from delivery when later arrivals change contention. Medium-only policies benchmark a fixed allocation, so comparisons measure combined destination and tier decisions. Tests exercise queue visibility at the same timestamp, running contention, deterministic ties, and explicit rejection without destination substitution.
