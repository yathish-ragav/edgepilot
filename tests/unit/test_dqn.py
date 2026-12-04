from pathlib import Path

import numpy as np
import pytest
import torch

from edgepilot.rl.dqn import DQN, DQNConfig, ReplayBuffer, Transition, bellman_targets
from edgepilot.rl.environment import STATE_SIZE, AgentObservation, ObservationScales, RewardConfig


def observation(*allowed: int) -> AgentObservation:
    mask = np.zeros(9, dtype=np.int8)
    mask[list(allowed)] = 1
    return AgentObservation(state=np.ones(STATE_SIZE, dtype=np.float32), action_mask=mask)


def test_masks_exploration_and_greedy_selection() -> None:
    agent = DQN(DQNConfig(hidden_layers=(4,)), seed=1)
    with torch.no_grad():
        agent.online[-1].weight.zero_()
        agent.online[-1].bias.copy_(torch.arange(9))
    assert agent.select(observation(1, 4)) == 4
    assert {agent.select(observation(1, 4), 1) for _ in range(30)} == {1, 4}
    assert agent.select(observation(), 0) is None
    assert agent.select(observation(), 1) is None


def test_replay_wraparound_seeded_sampling_and_ownership() -> None:
    first, second = ReplayBuffer(2, 3), ReplayBuffer(2, 3)
    current = observation(2)
    for reward in range(3):
        for replay in (first, second):
            replay.append(Transition(current, 2, float(reward), observation(0), False))
    current["action_mask"][2] = 0
    current["state"][:] = 0
    sample = first.sample(2)
    assert [item.reward for item in sample] == [item.reward for item in second.sample(2)]
    assert {item.reward for item in sample} == {1.0, 2.0}
    for item in sample:
        assert item.observation["action_mask"][2]
        assert item.observation["state"][0] == 1
        assert item.next_observation["action_mask"][0]
    with pytest.raises(ValueError, match="mask"):
        first.append(Transition(current, 2, 0.0, observation(), True))


def test_bellman_masks_terminal_and_empty_rows() -> None:
    targets = bellman_targets(
        torch.tensor([1.0, 2.0, 3.0, 4.0]),
        torch.tensor([[99.0, 4.0], [99.0, 4.0], [99.0, 4.0], [-2.0, -4.0]]),
        torch.tensor([[False, True], [True, True], [False, False], [False, True]]),
        torch.tensor([False, True, False, False]),
        torch.tensor([0.5, 0.5, 0.5, 0.25]),
    )
    torch.testing.assert_close(targets, torch.tensor([3.0, 2.0, 3.0, 3.0]))


def test_online_update_target_sync_and_checkpoint_round_trip(tmp_path: Path) -> None:
    config = DQNConfig(hidden_layers=(4,), batch_size=1, target_sync_updates=2)
    agent = DQN(config, seed=5)
    initial = [param.detach().clone() for param in agent.online.parameters()]
    assert agent.update() is None
    agent.replay.append(Transition(observation(3), 3, 1.0, observation(), True))
    assert agent.update() > 0
    assert any(
        not torch.equal(p, old) for p, old in zip(agent.online.parameters(), initial, strict=True)
    )
    assert all(
        torch.equal(p, old) for p, old in zip(agent.target.parameters(), initial, strict=True)
    )
    assert agent.update() > 0
    for online, target in zip(agent.online.parameters(), agent.target.parameters(), strict=True):
        torch.testing.assert_close(online, target)

    scales, reward = ObservationScales(priority=5), RewardConfig(delivery=3)
    path = tmp_path / "model.pt"
    agent.save(path, scales, reward, {"seed": 5})
    loaded, loaded_scales, loaded_reward, metadata = DQN.load(path)
    assert (loaded.config, loaded_scales, loaded_reward, metadata) == (
        config,
        scales,
        reward,
        {"seed": 5},
    )
    for original, restored in zip(
        agent.online.parameters(), loaded.online.parameters(), strict=True
    ):
        torch.testing.assert_close(original, restored, atol=0, rtol=0)
    assert loaded.select(observation(0, 4, 6)) == agent.select(observation(0, 4, 6))
