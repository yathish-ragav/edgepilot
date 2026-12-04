# ADR-011 · CPU DQN training and paired evaluation

**Status** — Accepted within the reviewed EP-014 implementation scope.

## Context and decision

Use a native CPU PyTorch DQN with a configurable ReLU MLP, linear outputs for the nine actions, an online network and a frozen target network. The initial settings are two 128-unit hidden layers, Adam at 0.001, discount 0.99, batch 64, FIFO replay capacity 50,000, and gradient norm clip 10. Epsilon decreases linearly from 1.0 to 0.05 over 2,500 arrival steps. Train once per eligible replay insertion after a full batch is available and synchronize the target every 100 optimizer updates. Minibatches sample uniformly without replacement and use Smooth L1 loss with transition point 1. Greedy ties select the lowest valid index.

Exploration samples uniformly from the permitted actions. Greedy selection and the target maximum ignore masked Q-values. For reward `r`, a selectable successor uses `r + gamma^k * max_valid Q_target`, where `k` is the transition span in arrival decisions. Terminal and all-masked successors have zero direct bootstrap. The collector coalesces consecutive forced no-action steps after a learned action, summing intervening rewards with within-span discounts before bootstrapping at the next selectable state. Forced steps at the beginning of an episode have no preceding action and appear only in episode accounting. Replay stores both encoded state components and the selected action.

Checkpoints contain versioned online weights, model settings, observation scales, reward settings, seed, and experiment metadata. Loading restores inference on CPU. Full optimizer, replay, and random-stream resumption is deferred.

## Experiment design

Training uses seeds starting at 0. Eight fixed validation workloads use seeds 1,000,000 through 1,000,007 and are evaluated greedily before and after training. Sixteen held-out workloads use seeds 2,000,000 through 2,000,015. Each split cycles through the same four workload profiles crossed with two infrastructure conditions, with the condition varying fastest. The last checkpoint is evaluated against the four existing baselines on exactly the same held-out tasks and infrastructure. Validation is observational in the reference run. Held-out results are used for reporting.

The CLI runs with one CPU thread and deterministic PyTorch algorithms. Exports record the workload recipes, seeds, hyperparameters, per-update losses, per-episode epsilon endpoints, research metrics, and source and model provenance. Held-out reports also contain effective scenarios and task snapshots. Reproducibility evidence is tied to the recorded platform and versions.

## Dependency trade-offs and validation

Gymnasium supplies the environment interface, NumPy supplies typed feature arrays, and PyTorch supplies CPU tensor operations, automatic differentiation, and the optimizer. They add MIT, BSD-3-Clause, and BSD-style licensed dependencies respectively, along with their locked transitives. The explicit CPU wheel index and Ubuntu x86-64 Python 3.11 lock avoid CUDA runtime packages. The additional wheel increases install time and requires ongoing dependency and security maintenance. A native learner avoids a larger RL framework while requiring the project to maintain replay, masking, and checkpoint behavior.

Unit and CLI tests check the masks, Bellman calculations, replay eviction, parameter updates, synchronization, checkpoint round-trip, and paired evaluation. The [EP-014 experiment record](../development/ep-014-dqn-results.md) contains the reference run and its limitations.
