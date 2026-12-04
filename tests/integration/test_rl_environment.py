import numpy as np
import pytest
from gymnasium.utils.env_checker import check_env
from gymnasium.wrappers import TimeLimit

from edgepilot.baselines.policies import Baseline
from edgepilot.domain.models import (
    CpuAllocationTier,
    DestinationInstance,
    ExecutionDestination,
    Task,
)
from edgepilot.evaluation.workloads import Conditions, WorkloadKind, generate_scenario
from edgepilot.networking import LinkConfig, LinkDirection, LinkKey
from edgepilot.rl.dqn import DQN, DQNConfig
from edgepilot.rl.environment import STATE_SIZE, EdgePilotEnv, RewardConfig
from edgepilot.rl.experiment import _training_episode
from edgepilot.simulation.research import ResearchScenario, run_research

LOCAL = DestinationInstance(ExecutionDestination.LOCAL, "a")
OTHER = DestinationInstance(ExecutionDestination.LOCAL, "b")
EDGE = DestinationInstance(ExecutionDestination.EDGE, "e")
EDGE_2 = DestinationInstance(ExecutionDestination.EDGE, "e2")
CLOUD = DestinationInstance(ExecutionDestination.CLOUD, "c")


def task(name: str, arrival: float, deadline: float, cycles: float = 75) -> Task:
    return Task(name, "a", 8, 4, cycles, 1, arrival, deadline)


def scenario(tasks: tuple[Task, ...], remote: bool = False) -> ResearchScenario:
    destinations = (OTHER, LOCAL, EDGE, EDGE_2, CLOUD) if remote else (LOCAL,)
    links = (
        tuple(
            LinkConfig(LinkKey("a", destination), LinkDirection(40, 0.1), LinkDirection(80, 0.2))
            for destination in (EDGE, EDGE_2, CLOUD)
        )
        if remote
        else ()
    )
    return ResearchScenario("test", tuple((item, 100) for item in destinations), links, tasks)


def test_gym_checker_and_nine_action_mapping() -> None:
    env = EdgePilotEnv(lambda _: scenario((task("first", 0, 30),), remote=True))
    check_env(env, skip_render_check=True)
    for index, expected in enumerate((LOCAL, EDGE, CLOUD)):
        for offset, tier in enumerate(CpuAllocationTier):
            observation, info = env.reset(seed=5)
            assert info["destinations"] == (LOCAL, EDGE, CLOUD)
            assert env.observation_space.contains(observation)
            assert observation["state"].shape == (STATE_SIZE,)
            np.testing.assert_array_equal(observation["action_mask"], np.ones(9))
            np.testing.assert_allclose(
                observation["state"][14:19], (40 / 950, 0.1 / 0.75, 80 / 950, 0.2 / 0.75, 1)
            )
            final, _, terminated, truncated, _ = env.step(index * 3 + offset)
            assert (terminated, truncated) == (True, False)
            assert not final["action_mask"].any()
            assert env.result is not None
            assert env.result.tasks[0].assignment.destination == expected
            assert env.result.tasks[0].assignment.tier == tier


def test_seeded_reset_replays_observations_rewards_and_results() -> None:
    env = EdgePilotEnv(
        lambda seed: generate_scenario(WorkloadKind.MIXED, Conditions.BALANCED, seed, 12)
    )

    def replay(seed: int) -> tuple[list, object]:
        observation, _ = env.reset(seed=seed)
        log = []
        while True:
            log.append((observation["state"].tobytes(), observation["action_mask"].tobytes()))
            observation, reward, terminated, truncated, info = env.step(1)
            log.append((reward, info))
            assert not truncated
            if terminated:
                return log, env.result

    assert replay(19) == replay(19)
    assert replay(19) != replay(21)


def test_same_time_arrivals_and_contention_keep_late_actions_available() -> None:
    workload = (
        task("first", 0, 9, 150),
        task("tie", 0, 9),
        task("short", 1, 1.25),
        task("later", 3, 9),
    )
    env = EdgePilotEnv(lambda _: scenario(workload))
    with pytest.raises(RuntimeError, match="reset"):
        env.step(2)
    observation, info = env.reset(seed=5)
    assert info["task_id"] == "first"
    assert observation["state"][5] == 1
    with pytest.raises(ValueError, match="mask"):
        env.step(3)
    observation, reward, terminated, _, info = env.step(2)
    assert not terminated and reward == 0
    assert (info["task_id"], info["now_s"]) == ("tie", 0)
    assert observation["state"][5] == 1  # Same-timestamp dispatch has not occurred.
    assert observation["state"][7] == 1 / 32
    observation, reward, _, _, info = env.step(2)
    assert info["task_id"] == "short"
    assert reward == 0
    assert observation["state"][5] == 0.25
    np.testing.assert_array_equal(observation["action_mask"], [1, 1, 1, 0, 0, 0, 0, 0, 0])
    _, reward, _, _, info = env.step(2)
    assert info["outcome_rewards"] == {
        "first": pytest.approx(2 - (2 / 9) / 2),
        "tie": pytest.approx(2 - (3 / 9) / 2),
        "short": -1,
    }
    assert reward == pytest.approx(3 - (5 / 9) / 2)
    _, reward, terminated, _, info = env.step(2)
    assert terminated
    assert info["outcome_rewards"].keys() == {"later"}
    assert env.result is not None
    assert sum(info["outcome_rewards"].values()) == reward
    assert env.result.resources[0].available_cpu_cycles_per_s == 100
    with pytest.raises(RuntimeError, match="reset"):
        env.step(2)


def test_all_masked_and_reward_for_explicit_no_action() -> None:
    # At 2**52, a positive compute duration below half a second rounds to zero.
    start = float(2**52)
    env = EdgePilotEnv(lambda _: scenario((task("impossible", start, start + 4, cycles=1),)))
    observation, _ = env.reset(seed=1)
    assert env.observation_space.contains(observation)
    assert not observation["action_mask"].any()
    with pytest.raises(ValueError, match="None"):
        env.step(0)
    _, reward, terminated, truncated, info = env.step(None)
    assert (reward, terminated, truncated) == (-1, True, False)
    assert info["outcome_rewards"] == {"impossible": -1}
    assert env.result is not None
    record = env.result.tasks[0]
    assert record.failure_reason == "policy proposed no action"
    assert not record.assignment_selected


def test_future_workload_cannot_change_current_observation() -> None:
    first = task("first", 0, 9)
    a = EdgePilotEnv(lambda _: scenario((first, task("different", 1, 2)), remote=True))
    b = EdgePilotEnv(lambda _: scenario((first, task("other", 0, 30, 50_000)), remote=True))
    np.testing.assert_array_equal(a.reset(seed=1)[0]["state"], b.reset(seed=1)[0]["state"])


def test_drained_metrics_and_snapshots_match_shared_policy_run() -> None:
    workload = generate_scenario(WorkloadKind.MIXED, Conditions.CONSTRAINED, 32, 12)
    env = EdgePilotEnv(lambda _: workload, reward=RewardConfig(latency_ratio_cap=0.5))
    env.reset(seed=32)
    rewards = {}
    for _ in workload.workload:
        _, _, terminated, _, info = env.step(1)
        assert not rewards.keys() & info["outcome_rewards"].keys()
        rewards.update(info["outcome_rewards"])
    assert terminated
    assert len(rewards) == len(workload.workload)
    assert env.result == run_research(workload, Baseline.LOCAL_ONLY)


def test_empty_environment_workload_is_rejected() -> None:
    env = EdgePilotEnv(lambda _: scenario(()))
    with pytest.raises(ValueError, match="nonempty"):
        env.reset(seed=0)


def test_late_completion_reward_uses_capped_latency_ratio() -> None:
    env = EdgePilotEnv(lambda _: scenario((task("late", 0, 0.25),)))
    env.reset(seed=0)
    _, reward, terminated, _, _ = env.step(2)
    assert terminated
    assert reward == 1 - 0.5 - 0.5 * 2
    assert env.result is not None
    assert env.result.metrics.deadline_misses == 1


def test_forced_step_reward_is_folded_into_preceding_replay_action() -> None:
    start = float(2**52)
    workload = (
        task("first", start, start + 8),
        task("impossible", start, start + 8, cycles=1),
        task("last", start + 4, start + 12),
    )
    env = EdgePilotEnv(lambda _: scenario(workload))
    agent = DQN(DQNConfig(hidden_layers=(4,), gamma=0.5), seed=1)
    steps, row = _training_episode(agent, env, seed=1, steps=0)
    assert steps == 3
    assert env.result is not None
    first, impossible, last = env.result.tasks
    first_reward = env.reward_config.outcome(first)
    last_reward = env.reward_config.outcome(last)
    assert not impossible.assignment_selected
    assert row["reward"] == first_reward - 1 + last_reward
    transition, terminal = sorted(agent.replay.sample(2), key=lambda item: item.terminated)
    assert transition.steps == 2
    assert transition.reward == 0.5 * (first_reward - 1)
    assert transition.next_observation["action_mask"].any()
    assert terminal.reward == last_reward


def test_external_time_limit_truncates_at_an_arrival() -> None:
    env = EdgePilotEnv(lambda _: scenario((task("first", 0, 9), task("later", 1, 9))))
    limited = TimeLimit(env, max_episode_steps=1)
    limited.reset(seed=1)
    observation, _, terminated, truncated, info = limited.step(1)
    assert truncated and not terminated
    assert info["task_id"] == "later"
    assert observation["action_mask"].any()
    assert env.result is None
    assert limited.reset(seed=1)[1]["task_id"] == "first"
