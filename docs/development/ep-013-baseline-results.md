# EP-013 baseline experiment results

The comparison ran 96 simulations using 24 paired workloads. Each of four workload profiles ran under balanced and constrained conditions with seeds 11, 29, and 47 and 48 tasks per seed. Each policy received the same 1,152 tasks in the same scenario and arrival order. The [research simulator commands](../interfaces/research-simulator.md) recreate the matrix.

Experiments used Python 3.11.15 on a dirty checkout based on `1fbdf0f2bdb0a5483e00294e633bf014ed35e473`. The simulator source digest was `8df2df6c53cc8b93a29faf4f495e13375e706b4d3bf2e550f7dbf80cc6594903`. The per-run JSON and CLI summaries were written to `/tmp/edgepilot-ep013/`. A second invocation of each matrix condition produced byte-identical JSON and summaries. Final CPU capacity was fully restored in every run.

## Pooled policy results

Nearest-rank P95 and mean latency use the pooled set of completed tasks per policy. Deadline misses include expired tasks and late deliveries. There were zero admission rejections in this matrix because every configured remote route was reachable. The unreachable-route behavior is covered by a targeted test.

| Policy | Completed | Expired | Missed deadlines | Mean latency (s) | P95 latency (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Local-only | 809 / 1152 | 343 | 679 | 4.7268 | 16.3000 |
| Edge-only | 687 / 1152 | 465 | 645 | 4.3519 | 12.0981 |
| Cloud-only | 844 / 1152 | 308 | 480 | 3.8056 | 10.5694 |
| Earliest predicted delivery | 1129 / 1152 | 23 | 205 | 2.5931 | 8.5489 |

## Completion rate and deadline miss rate by condition

Each cell gives completion rate followed by deadline miss rate, pooled over the 144 tasks in that condition. The denominators coincide here because all tasks were admitted.

| Workload and condition | Local-only | Edge-only | Cloud-only | Earliest delivery |
| --- | ---: | ---: | ---: | ---: |
| Compute-heavy, balanced | 41.7% / 91.0% | 69.4% / 45.1% | 100.0% / 0.0% | 100.0% / 0.0% |
| Compute-heavy, constrained | 26.4% / 97.2% | 34.7% / 91.0% | 66.0% / 58.3% | 94.4% / 37.5% |
| Communication-heavy, balanced | 100.0% / 0.0% | 100.0% / 0.0% | 100.0% / 0.0% | 100.0% / 0.0% |
| Communication-heavy, constrained | 96.5% / 13.2% | 18.1% / 93.1% | 48.6% / 76.4% | 95.8% / 14.6% |
| Latency-sensitive, balanced | 95.8% / 47.9% | 97.2% / 19.4% | 88.2% / 32.6% | 100.0% / 11.1% |
| Latency-sensitive, constrained | 88.2% / 74.3% | 39.6% / 92.4% | 33.3% / 95.8% | 95.8% / 56.9% |
| Mixed, balanced | 63.2% / 70.1% | 85.4% / 20.1% | 96.5% / 11.1% | 100.0% / 4.9% |
| Mixed, constrained | 50.0% / 77.8% | 32.6% / 86.8% | 53.5% / 59.0% | 97.9% / 17.4% |

Under constrained communication-heavy conditions, Local-only had one more completion and two fewer deadline misses than earliest-delivery. The miss difference was concentrated in seed 29, where the counts were 12 and 14, respectively. Under constrained latency-sensitive conditions, earliest-delivery still missed 82 of 144 deadlines.

These are descriptive results from three synthetic seeds per condition. The fixed-destination policies use Medium while the heuristic can vary the tier, so the matrix combines the effects of offloading and CPU allocation. The underlying network model does not simulate shared bandwidth contention or retransmissions. Latency summaries reflect each policy's completed-task population. The experiment contains no hardware, energy, or learned-agent measurements.
