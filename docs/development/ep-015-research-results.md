# EP-015 · DQN validation and analytical energy evaluation

## Protocol and reproduction

Use Ubuntu x86-64, Python 3.11, the locked dependencies, and the Git source checkout. Run both phases from the same source state. The output directory must be new for preparation.

```sh
uv sync --locked --all-groups
study_dir=results/ep-015-replay
uv run --no-sync python -m edgepilot.rl.research_study prepare "$study_dir" --workers 6
uv run --no-sync python -m edgepilot.rl.research_study final "$study_dir"
```

The measured run uses `results/ep-015/`. The `prepare` phase writes `protocol.json` before training and `selection.json` after validation. Each `<candidate>-<learner-seed>.json` contains the training and validation configuration, rewards, per-update losses, per-episode epsilon endpoints, and step counts. Matching `.pt` files contain the weights. The `final` phase checks the protocol against the source and the selected checkpoint digests before generating final workloads. Its `final.json` contains effective scenarios, individual simulations, embedded v2 simulator snapshots, overall and per-condition summaries, seed-block means, learner means, stage energy, and source and model provenance. This is a separate study schema version 1. Output artifacts and checkpoints are Git-ignored. Preparation can take `--power path/to/power.json` with numeric overrides whose keys are listed in the protocol.

### Training and model selection

The reference reproduces EP-014's 128 episodes, 32 tasks per episode, and default agent, including learner seed 17. All configurations train on a shared prefix of workload seeds starting at zero and cycle through the four profiles crossed with balanced and constrained infrastructure. Learner seeds 17, 43, and 71 each initialize the network, replay draw stream, and exploration. The reference uses a 128×128 hidden network, Adam at 0.001, batch and warm-up of 64, a target sync every 100 updates, and epsilon 1.00 to 0.05 over 2,500 arrival steps. The other default settings are recorded in `protocol.json`.

The two longer runs change only episode count. The exploration, learning-rate, target-sync, and batch variants each change one setting relative to the 512-episode control. The batch size also determines replay warm-up in the accepted implementation, so the batch experiment couples those factors. One arrival step advances each submitted task, including forced no-action steps. Per-run optimizer update counts are recorded separately.

Greedy validation uses eight workloads at seeds 1,000,000–1,000,007, one per profile-condition pair. Rank modified candidates by lower mean validation deadline miss rate, higher mean completion rate, lower mean run latency, then lexicographic name. Each score weights the eight workloads and three learners equally. The unchanged reference provides a separate comparison. The modified winner is eligible even if its validation score trails the reference. Historical results from [EP-013](ep-013-baseline-results.md) and [EP-014](ep-014-dqn-results.md) are benchmarks.

Chronological reward shares credit across arrivals. Outcomes from earlier admissions can enter the current decision's reward, and forced steps after a learned action are coalesced with their original discount. Validation re-scores fixed trajectories with twice the latency coefficient to assess score sensitivity. The accepted reward, collector, observations, action mask, and policy safety remain the training and inference contracts. Queue depth and instantaneous free CPU omit backlog demands, release times, and in-flight predecessors. The validation diagnostic measures absolute delivery prediction error for completed remote tasks with a timestamped admission projection. Compute and download durations are fixed for that action, so the difference measures error in predicted compute start and implicitly queue wait. Expiry and missing projections are outside the error sample.

### Final design and metric populations

Cross the four workload profiles and two infrastructure conditions with five new seed blocks, 3,000,000–3,000,004. Each generated 32-task scenario is shared by all policies and learner seeds. The planned 400 simulations consist of four deterministic baseline runs and six learned policy runs per scenario. Local-only, Edge-only, and Cloud-only always use Medium CPU. Earliest-delivery and both DQN configurations can vary the tier. The reference family includes the original training configuration and two additional learner seeds.

- **Completion** divides delivered tasks by submissions. **Deadline miss rate** divides expired and late-delivered tasks by deadline-applicable tasks, excluding rejected submissions.
- **Mean and nearest-rank P95 latency** use delivered tasks and measure delivery minus arrival. P95 is computed within each run before averaging. Different policies can deliver different subsets.
- **Throughput** divides delivered tasks by scenario makespan, from first arrival to last terminal timestamp. **CPU utilization** integrates reserved CPU over the same span and divides by destination nominal capacity × span. Each local device, the edge, and the cloud are reported separately.
- **Offloading and tier shares** count admitted assignments, including later expirations, and divide by total admitted assignments. Offloading shares group Local, Edge, and Cloud. Tier shares count accepted Low, Medium, and High tiers at admission.
- **Energy** is summed over actual stage intervals. The ratio denominators are submissions, deliveries, and on-time deliveries. All energy ratios include expenditure on unsuccessful work in the numerator. [Energy model and synthetic power assumptions](../decisions/ADR-012-analytical-energy-accounting.md)
- **Aggregation and uncertainty** use run-level metrics, with undefined values serialized as `null` and excluded from means. Average learner replicates and conditions within each workload seed block, then average the five seed blocks. Report between-block sample SD as descriptive workload variability. Separately average workloads within each learner seed and report sample SD across the three learner means. Each per-condition summary applies the same method within its condition cell. These descriptive SDs use workload blocks and trained models as their units of replication.

## Validation and held-out results

### Validation

| Candidate | Episodes | Change from default DQN | Completion | Deadline miss | Mean latency (s) |
| --- | ---: | --- | ---: | ---: | ---: |
| EP-014 reference | 128 | Defaults | 87.24% | 27.08% | 2.962 |
| Duration | 512 | Defaults | 88.15% | 31.90% | 3.727 |
| Duration | 1,024 | Defaults | 87.24% | 29.82% | 3.716 |
| Slower exploration | 512 | 10,000-step decay | 76.43% | 42.97% | 4.141 |
| **Lower learning rate** | **512** | **Adam 0.0003** | **90.10%** | **23.57%** | **2.853** |
| Slower target sync | 512 | 400 updates | 86.46% | 30.21% | 3.417 |
| Larger batch and warm-up | 512 | 128 transitions | 88.67% | 31.64% | 3.517 |

Lowering the learning rate produced the best validation result under the frozen criterion. Extending the default training budget alone increased the miss rate relative to 128 episodes. The schedule, target sync, and batch cases provide evidence for the tested settings under this budget. They give limited information about interactions between settings or convergence.

Doubling the latency penalty in the offline re-score reduced mean greedy episode reward from 39.88 to 31.82 for the selected candidate and from 37.03 to 29.19 for the reference. Both scores retained the same ordering for those two configurations. The diagnostic measures objective sensitivity on fixed trajectories. Training with different credit or coefficient settings could produce different trajectories. For the selected model, the admission-derived wait diagnostic covered 365 of 415 remote admissions with 0.079 s mean absolute error. The reference covered 400 of 496 with 0.079 s error. The diagnostic is conditional on completed, timestamped projections and leaves the usefulness of adding a wait feature untested.

Preparation took **248.11 s** with six worker processes and one PyTorch CPU thread per process, including the validation and diagnostics. The 21 fits ran 11,136 episodes and 356,352 arrival steps. Reference per-learner training times were 15.81, 11.52, and 14.04 s for seeds 17, 43, and 71, with 4,096 arrival steps and 4,033 updates each. The selected model took 65.92, 51.17, and 52.28 s, with 16,384 arrival steps and 16,321 updates each. The per-model timer includes the initial and final validation passes. Worker contention affects individual wall times.

The seed-17 reference rerun on the historical EP-014 benchmark reproduced 458 deliveries and 112 deadline misses. The historical export is `results/ep-015/historical-reference-evaluation.json`.

```sh
uv run --no-sync edgepilot dqn-evaluate --tasks 32 \
  --checkpoint "$study_dir/reference-128-17.pt" \
  --output "$study_dir/historical-reference-evaluation.json"
```

### Held-out comparison

The final run completed **400 simulations on 40 paired workloads** in **7.91 s** end to end, including **5.55 s** for the timed evaluation and summary construction. Each fixed policy and each trained model saw 1,280 tasks. Completion and miss uncertainty below is sample SD in percentage points across five workload seed blocks.

| Policy | Completion (%) | Deadline miss (%) | Mean latency (s) | Mean run P95 (s) | Throughput (tasks/s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Local-only | 71.80 ± 2.64 | 56.48 ± 3.64 | 6.651 | 11.728 | 1.068 |
| Edge-only | 63.59 ± 1.12 | 52.34 ± 0.55 | 5.278 | 7.672 | 1.019 |
| Cloud-only | 75.78 ± 1.07 | 38.13 ± 2.22 | 3.940 | 5.920 | 1.250 |
| Earliest-delivery | **98.83 ± 1.03** | **14.61 ± 2.77** | **2.467** | **4.131** | **1.712** |
| EP-014 reference DQN | 86.93 ± 1.74 | 26.61 ± 3.01 | 3.134 | 5.609 | 1.440 |
| Validation-selected DQN | 89.51 ± 2.41 | 23.75 ± 2.64 | 3.071 | 5.442 | 1.481 |

The selected DQN improved completion by **2.58 percentage points** and reduced misses by **2.86 points** relative to the reference. The paired differences had workload-block SDs of 1.53 and 1.31 points, respectively. Both improvements occurred in all five workload blocks. Earliest-delivery led the selected DQN by **9.32 points** for completion and **9.14 points** for fewer misses. Paired SDs were 1.81 and 1.38 points.

| Profile and infrastructure | Local miss % | Edge miss % | Cloud miss % | Earliest miss % | Ref. DQN miss % | Selected DQN miss % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Compute-heavy, balanced | 89.38 | 42.50 | 0.00 | 0.00 | 8.13 | 1.46 |
| Compute-heavy, constrained | 97.50 | 87.50 | 55.00 | 32.50 | 60.21 | 53.33 |
| Communication-heavy, balanced | 1.25 | 1.25 | 0.00 | 0.00 | 0.42 | 1.25 |
| Communication-heavy, constrained | 15.00 | 88.75 | 69.38 | 11.25 | 20.00 | 18.96 |
| Latency-sensitive, balanced | 45.00 | 15.63 | 30.00 | 8.13 | 17.92 | 14.38 |
| Latency-sensitive, constrained | 69.38 | 89.38 | 90.63 | 46.88 | 64.58 | 63.96 |
| Mixed, balanced | 56.88 | 15.00 | 7.50 | 2.50 | 6.04 | 4.79 |
| Mixed, constrained | 77.50 | 78.75 | 52.50 | 15.63 | 35.63 | 31.88 |

Earliest-delivery had fewer deadline misses in all eight cells. Cloud-only beat the selected DQN on balanced compute-heavy and balanced communication-heavy workloads. Local-only beat it under constrained communication-heavy conditions. The reference DQN also had fewer misses in the balanced communication-heavy cell.

Across learner seeds 17, 43, and 71, the selected DQN completed 91.41%, 92.66%, and 84.45%, with 21.09%, 23.91%, and 26.25% deadline misses. The reference completed 87.66%, 89.38%, and 83.75% with 23.28%, 27.66%, and 28.91% misses. Learner SDs for selected completion and miss rates were **4.42 and 2.58 points**, versus **2.88 and 2.95 points** for the reference.

### Modeled energy and resource usage

| Policy | Total J/workload ± workload SD | Mobile J/workload | Remote J/workload | J/submitted | J/completed | J/on-time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Local-only | 110.61 ± 4.91 | 110.61 | 0.00 | 3.46 | 6.58 | 24.64 |
| Edge-only | 307.12 ± 15.22 | 76.87 | 230.24 | 9.60 | 21.49 | 50.59 |
| Cloud-only | 437.68 ± 19.91 | 82.11 | 355.57 | 13.68 | 19.39 | 32.71 |
| Earliest-delivery | 378.55 ± 23.65 | 59.60 | 318.95 | 11.83 | 12.00 | 15.03 |
| EP-014 reference DQN | 353.46 ± 16.69 | 61.48 | 291.98 | 11.05 | 13.95 | 18.94 |
| Validation-selected DQN | 367.50 ± 20.96 | 53.65 | 313.85 | 11.48 | 13.32 | 18.78 |

The selected DQN used about 14.03 more modeled joules per workload than the reference, with 7.84 fewer mobile joules and 21.87 more remote compute joules. Learner SD for total energy per workload was 14.30 J for the selected model and 30.04 J for the reference. Local-only had the lowest total energy and delivered fewer on-time results. Earliest-delivery used more total modeled energy than the DQNs and incurred fewer modeled joules per on-time completion. The energy ratios are means of run-level ratios.

Percentages below show utilization in each destination pool and shares of admitted assignments.

| Policy | CPU utilization A / B / Edge / Cloud (%) | Destination Local / Edge / Cloud (%) | Tier Low / Medium / High (%) |
| --- | --- | --- | --- |
| Local-only | 66.59 / 75.87 / 0 / 0 | 100 / 0 / 0 | 0 / 100 / 0 |
| Edge-only | 0 / 0 / 55.25 / 0 | 0 / 100 / 0 | 0 / 100 / 0 |
| Cloud-only | 0 / 0 / 0 / 42.00 | 0 / 0 / 100 | 0 / 100 / 0 |
| Earliest-delivery | 35.80 / 37.77 / 27.53 / 27.11 | 52.42 / 23.28 / 24.30 | 6.25 / 0 / 93.75 |
| EP-014 reference DQN | 20.74 / 25.17 / 9.93 / 29.63 | 34.82 / 16.54 / 48.65 | 4.95 / 27.97 / 67.08 |
| Validation-selected DQN | 23.40 / 28.26 / 16.50 / 28.93 | 42.47 / 23.91 / 33.62 | 15.47 / 12.84 / 71.69 |

### Reproducibility and limitations

The experiment recorded source revision `a442b6182e68b58f974f2bf780156867842834bf` with the EP-015 working tree and package-source SHA-256 `c49ccc623b19cbdd8a57573bff2d11f6d5bd744c8f4976d9b63da21e2bece325`. It ran on Python 3.11.15, PyTorch 2.8.0+cpu, NumPy 2.4.6, and Gymnasium 1.4.0. `final.json` contains the frozen protocol and selection digests. The checkpoints, training histories, and 400 individual results are local artifacts. A complete final-phase replay from the frozen checkpoints reproduced every exported field except the new elapsed time.

The final workloads use fresh seeds within the same profile generator and infrastructure conditions seen during training. They support within-family generalization only. The small numbers of workload blocks and learners limit uncertainty inference. Earliest-delivery uses detailed simulator projections, while the current DQN receives aggregate queue and CPU features. The policies therefore differ in information and in their destination and tier choices. Convergence remains unverified. Energy uses synthetic fixed power assumptions and static links, with no hardware measurement or claim of real-world savings.

Ruff lint, Ruff formatting, and Git whitespace checks passed. All **361 tests** passed, including the original 345. Statement coverage was **2,443/2,571 (95.02%)**. The v1 CLI export retained SHA-256 `ae7b58d9f518317a25d31815f655ec16802d4ef5e3323058ff23b679ab270f5c`.
