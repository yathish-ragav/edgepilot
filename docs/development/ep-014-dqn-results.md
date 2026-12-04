# EP-014 CPU DQN experiment

## Reproduction

Run from the source checkout on Ubuntu x86-64 with Python 3.11 and the locked dependencies. Use an output directory outside the repository or an ignored directory.

```sh
uv sync --locked --all-groups
output_dir="$(mktemp -d)"
uv run --no-sync edgepilot dqn-train --episodes 128 --tasks 32 --seed 17 \
  --checkpoint "$output_dir/dqn.pt" --output "$output_dir/training.json"
uv run --no-sync edgepilot dqn-evaluate --tasks 32 \
  --checkpoint "$output_dir/dqn.pt" --output "$output_dir/evaluation.json"
```

Training also accepts `--config` with a JSON object containing any of `dqn`, `scales`, or `reward`. Each section overrides the corresponding values in the [observation](../decisions/ADR-004-rl-observation-action-space.md), [reward](../decisions/ADR-010-rl-environment-reward.md), and [training](../decisions/ADR-011-dqn-training-evaluation.md) contracts. For example, `{"dqn":{"hidden_layers":[64,64],"batch_size":32}}` changes the architecture and batch size.

The training JSON contains per-episode reward, losses and mean loss, epsilon endpoints, completion and deadline metrics, and virtual-time latency metrics. Its configuration and seed recipe reconstruct the training and validation inputs. The evaluation JSON includes every effective held-out scenario and the five policies' task and resource snapshots and metrics. Both reports identify the source and checkpoint. The commands require a Git source checkout for source provenance.

## Run and observed learning

The reference run used the EP-014 working tree based on `98762fbad2e984503dbdf8f05d4a3c7b7164caeb`. The source tree was dirty, with package source SHA-256 `417e05c350970c78fe8c1425c8239629f3d8b07c176ce3ed6dfe882ade5fed32`. The checkpoint SHA-256 was `abda52b533aaa0dc3f446d281549b1deb83fa2d8f490220e900dc30e5cb0ec4a`. Python 3.11.15, PyTorch 2.8.0+cpu, Gymnasium 1.4.0, and NumPy 2.4.6 ran with one PyTorch CPU thread.

Training took **9.115 s** including the two validation passes, and excluding CLI import, model serialization, and held-out evaluation. The run used **128 episodes, 4,096 training arrival steps, and 4,033 optimizer updates**. The agent seed was 17, the workload seeds were 0–127, and all episodes contained 32 tasks. Training, validation, and held-out evaluation each used the same profile cycle with disjoint workload seeds. The final checkpoint went directly to held-out evaluation.

Mean exploratory episode reward went from **24.02** in the first 16 episodes to **28.73** in the final 16. Epsilon fell from 1.00 to 0.05, so these returns include the effect of decreasing exploration. Mean Huber loss over the first and last 256 optimizer updates was **0.780** and **1.860** respectively. On the eight fixed validation workloads, greedy mean episode reward went from **7.11** before training to **40.23** after training. Completion changed from **76.17%** to **87.50%**, and deadline misses from **65.23%** to **23.05%**. These results demonstrate improvement over the initialized policy on the validation workloads. The loss trend and single learner seed give limited evidence about training stability.

## Held-out comparison

Local-only, Edge-only, and Cloud-only use Medium CPU allocation (50% of nominal capacity). DQN and earliest-delivery can select Low, Medium, or High. The comparison therefore evaluates joint destination and resource-allocation policies.

There were 16 held-out workloads and 32 tasks per workload, for 512 tasks per policy and 80 total simulations. The workloads cover four task profiles, two infrastructure conditions, and two distinct seeds per profile-condition pair. The same workload and infrastructure were passed to all policies for each paired run. Completion uses all submitted tasks as the denominator. Deadline miss rate uses deadline-applicable tasks and counts expiry and late completion. All 512 tasks were deadline-applicable for each policy. Latency includes only completed tasks, pooled across runs, with nearest-rank P95.

| Policy | Completed | Completion | Expired | Deadline misses | Miss rate | Mean latency (s) | P95 latency (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| DQN | 458 | 89.45% | 54 | 112 | 21.88% | 2.4387 | 7.2228 |
| Local-only | 369 | 72.07% | 143 | 285 | 55.66% | 4.5370 | 16.6750 |
| Edge-only | 323 | 63.09% | 189 | 269 | 52.54% | 4.2606 | 12.1699 |
| Cloud-only | 383 | 74.80% | 129 | 200 | 39.06% | 3.5843 | 9.7052 |
| Earliest delivery | 502 | 98.05% | 10 | 78 | 15.23% | 2.3005 | 7.4275 |

The DQN improved on the three fixed policies for completion and deadline misses. Earliest-delivery completed 44 additional tasks and missed 34 fewer deadlines than DQN. The policies complete different sets of tasks, so the P95 differences are conditional on successful delivery. The observation and destination-selection rules also differ between DQN and earliest-delivery. The results are specific to one training seed and synthetic static-link workloads. Cross-seed confidence intervals, load and topology generalization, and convergence remain open.

A second run took 9.196 s and reproduced the checkpoint byte for byte, the training JSON apart from elapsed time, and the held-out evaluation JSON byte for byte.

The checkpoint and detailed JSON outputs are local experiment artifacts and are excluded from the change.
