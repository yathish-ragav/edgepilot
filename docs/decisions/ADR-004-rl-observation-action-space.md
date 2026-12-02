# ADR-004: Reinforcement Learning Observation and Action-Space Design

- **Status:** Proposed
- **Decision date:** 2026-12-02

## 1. Context

EdgePilot uses deep reinforcement learning to select task execution destinations and CPU allocation tiers in a dynamic edge-cloud computing environment.

The agent must observe relevant system conditions and select actions without directly modifying infrastructure resources.

The observation and action interfaces must remain consistent across DQN training, evaluation and deterministic baseline policies.

## 2. Design Principles

The RL interface must:

- Represent information available at the scheduling decision time.
- Include task, device, infrastructure and network conditions.
- Use normalized numerical features.
- Represent destination selection and CPU allocation jointly.
- Separate policy decisions from safety validation and execution.
- Support reproducible training and evaluation.
- Avoid exposing future information to the agent.

## 3. Observation Structure

The proposed observation contains:

1. A normalized 20-dimensional system-state vector.
2. A 9-element binary action-feasibility mask.

The observation will use a structured Gymnasium Dict space.

The state component will use a floating-point Box space.

The action mask will use a nine-element binary space.

A custom DQN input encoder will concatenate the normalized state and action mask into a 29-dimensional network input.

## 4. System-State Features

### 4.1 Current Task: 5 Features

- Normalized input data size.
- Normalized output data size.
- Normalized computational requirement in CPU cycles.
- Normalized task priority.
- Normalized remaining deadline.

### 4.2 Local Device: 3 Features

- Remaining battery fraction.
- Available local CPU fraction.
- Estimated local queue waiting time.

### 4.3 Edge Server: 2 Features

- Available edge CPU fraction.
- Estimated edge queue waiting time.

### 4.4 Remote Cloud: 2 Features

- Available cloud CPU fraction.
- Estimated cloud queue waiting time.

### 4.5 Edge Network: 4 Features

- Available bandwidth.
- Round-trip time.
- Packet loss rate.
- Connectivity status.

### 4.6 Cloud Network: 4 Features

- Available bandwidth.
- Round-trip time.
- Packet loss rate.
- Connectivity status.

The initial system-state dimension is 20.


## 4.7 Canonical Feature Ordering

The 20-dimensional state vector uses the following fixed index mapping:

| Index | Feature |
|---:|---|
| 0 | Normalized task input size |
| 1 | Normalized task output size |
| 2 | Normalized task CPU cycles |
| 3 | Normalized task priority |
| 4 | Normalized remaining deadline |
| 5 | Local device battery fraction |
| 6 | Local available CPU fraction |
| 7 | Estimated local queue waiting time |
| 8 | Edge available CPU fraction |
| 9 | Estimated edge queue waiting time |
| 10 | Cloud available CPU fraction |
| 11 | Estimated cloud queue waiting time |
| 12 | Edge available bandwidth |
| 13 | Edge network round-trip time |
| 14 | Edge packet loss rate |
| 15 | Edge connectivity status |
| 16 | Cloud available bandwidth |
| 17 | Cloud network round-trip time |
| 18 | Cloud packet loss rate |
| 19 | Cloud connectivity status |

This ordering is part of the model interface and must remain stable across training, evaluation, checkpointing and inference.

Any future change to the feature schema must be documented and accompanied by an appropriate model-version change.


## 5. Feature Normalization

Continuous features must be normalized using documented, configurable bounds.

The initial normalization method will use bounded scaling to the interval [0, 1].

Values outside configured bounds must be clipped and handled consistently.

Binary connectivity features will use 0 and 1.

Normalization parameters must be stored with experiment configurations and model checkpoints.

Normalization must not use future evaluation data to determine training-time statistics.


## 6. Queue-Wait Observation

The observation includes one estimated queue-wait feature for each execution destination:

- Local device queue.
- Edge server queue.
- Remote cloud queue.

These features represent estimated waiting time at the scheduling decision point.

Queue-wait estimates must be derived exclusively from the current simulator state.

The estimate must consider:

- Currently running tasks.
- Remaining execution times of active tasks.
- Active CPU reservations.
- Tasks already waiting in the destination queue.
- The configured queue discipline.
- Destination CPU capacity and current availability.

The initial implementation uses strict FIFO scheduling.

Therefore, queued tasks must be considered in their existing queue order, and a blocked queue head must not be bypassed.

### 6.1 Reference Queue-Wait Estimate

The observation provides one reference queue-wait estimate per destination.

The reference estimate is calculated using a documented reference CPU allocation tier and the current destination state.

It is an approximation intended to provide the agent with a consistent representation of destination congestion.

It must not be interpreted as an exact waiting-time prediction for every possible action.

The initial reference CPU allocation tier is Medium (50% of nominal destination CPU capacity) for all destinations.

### 6.2 Action-Specific Feasibility

Actual dispatch feasibility and deadline feasibility must be evaluated separately for each proposed destination and CPU allocation tier.

The safety and scheduling layers must account for:

- The requested CPU allocation tier.
- Available destination capacity.
- Existing resource reservations.
- Tasks ahead in the FIFO queue.
- Expected remaining execution times.
- Upload and download requirements where applicable.
- The task's remaining deadline.

Temporary CPU contention must not automatically invalidate an action when the destination supports queueing.

### 6.3 Prediction Validation

The simulator must record estimated queue waiting time and actual queue waiting time separately.

Evaluation must measure the prediction error of the reference queue-wait estimates.

The initial implementation must document the estimation method and its assumptions.

The agent must not receive future task arrivals, future execution outcomes or other future simulation information.

Any later change to the queue-wait representation must be documented and versioned consistently with the observation schema.

## 7. Action Space

The action space contains nine discrete joint actions.

Each action combines one execution destination with one CPU allocation tier.

Destination indices:

- 0: Local device.
- 1: Edge server.
- 2: Remote cloud.

CPU tier indices:

- 0: Low, 25% of nominal destination CPU capacity.
- 1: Medium, 50% of nominal destination CPU capacity.
- 2: High, 75% of nominal destination CPU capacity.

The stable action encoding is:

action = 3 * destination_index + tier_index

Action mapping:

- 0: Local-Low.
- 1: Local-Medium.
- 2: Local-High.
- 3: Edge-Low.
- 4: Edge-Medium.
- 5: Edge-High.
- 6: Cloud-Low.
- 7: Cloud-Medium.
- 8: Cloud-High.

## 8. Action Feasibility Mask

The observation includes a binary mask with one entry for each of the nine actions.

A value of 1 means the action is currently permitted for consideration.

A value of 0 means the action is currently prohibited by hard feasibility constraints.

The mask must account for conditions such as:

- Destination availability.
- Network connectivity.
- Battery safety constraints.
- Impossible allocation requests.
- Known deadline infeasibility.
- Other explicitly defined hard safety restrictions.

Temporary CPU contention must not automatically invalidate an action when the scheduler supports queueing.

The safety layer remains authoritative and must validate the selected action before execution.

If no action is feasible, the environment must use the documented safe fallback or record that no feasible destination exists.


### 8.1 No-Feasible-Action Handling

The environment must explicitly handle a state in which all nine action-mask entries are zero.

The DQN must never perform an argmax or random exploration over an empty feasible-action set.

The environment must invoke the documented deterministic fallback where one exists.

If no safe fallback exists, the task must receive an explicit infeasible outcome, with the reason recorded.

The fallback must not silently violate destination capacity, network constraints or battery safety limits.

The resulting transition and terminal status must be recorded consistently in the replay and evaluation interfaces.


## 9. DQN Integration

The DQN selects among the nine discrete actions.

The action-selection procedure must consider the feasibility mask.

During epsilon-greedy exploration, random actions must be sampled only from feasible actions.

During greedy selection, infeasible actions must not be selected.

The replay buffer must preserve the current and next action masks alongside each transition.

The target-value calculation must exclude infeasible next actions when computing the maximum next-state Q-value.

Terminal transitions must not bootstrap from a next-state action.

## 10. Separation of Responsibilities

The RL policy is responsible for proposing a destination and CPU allocation tier.

The safety layer validates the proposed decision.

The resource manager maintains CPU capacity and reservations.

The scheduler manages queues and dispatch.

The simulation engine processes events and execution.

The RL agent must not directly modify queues, CPU reservations or infrastructure state.

## 11. Baseline Compatibility

All baseline policies must use the same observation, action, safety and execution interfaces.

Baselines may use deterministic rules to choose actions, but they must not bypass the safety layer or resource manager.

This ensures that policy comparisons use the same simulator and execution semantics.


## Observation Sufficiency and Markov Assumption

The proposed 20-feature vector is the initial observation representation.

It must be evaluated for whether it contains sufficient information to predict relevant state transitions and rewards.

In particular, queue-wait estimates and aggregate resource availability may not capture every detail of concurrent task execution.

The initial implementation must not claim that the observation is a fully Markov state without supporting analysis.

If relevant historical information is required, the observation representation may be extended through a documented decision.

The DQN implementation must use the same observation schema during training and evaluation.


## 12. Consequences

- The agent receives a consistent representation of system conditions.
- Destination and CPU allocation are jointly optimized.
- Infeasible actions can be excluded from policy selection.
- The DQN can use masked action selection and target calculation.
- Baselines can be evaluated under identical execution conditions.
- Normalization and action encoding become reproducible experiment artifacts.

## 13. Validation Requirements

1. Every observation contains exactly 20 state features.
2. Every action mask contains exactly nine binary values.
3. Continuous features follow documented normalization bounds.
4. Connectivity values are binary.
5. Action identifiers map to the correct destination and CPU tier.
6. Temporary CPU contention does not incorrectly invalidate queueable actions.
7. Infeasible actions cannot be selected by the masked DQN.
8. Replay transitions preserve action masks.
9. DQN target calculation excludes infeasible next actions.
10. Terminal transitions do not bootstrap.
11. Baselines use the same safety and execution interfaces.
12. Identical seeds and configurations produce reproducible observations and decisions.