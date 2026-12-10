# EdgePilot roadmap

v1.0.0 establishes the deterministic research simulator, offline policy evaluation, and the console for inspecting and replaying runs. The phases below are proposals. Subsequent releases should advance when the corresponding interfaces and evidence are ready.

| Phase | Proposed work | Evidence for release |
| --- | --- | --- |
| Hardware integration | Bring up Raspberry Pi and other suitable single-board computers or edge controllers. Register physical nodes, discover their capabilities, and add infrastructure adapters for physical task execution. Build a hardware-in-the-loop harness. | Repeatable device registration, capability reports, and paired runs with measured latency, resource use and energy. Document instruments, calibration and measurement uncertainty. |
| Real-time intelligence | Collect live infrastructure telemetry, observe dynamic network conditions, and use them for adaptive resource allocation and real-time offloading. Define runtime safety, fallback and failure recovery. | Evaluate learned and deterministic policies against the same physical workloads and conditions. Exercise stale telemetry, rejected actions and unavailable nodes. Publish timing, resource and recovery evidence. |
| Distributed orchestration | Add multiple physical edge nodes, distributed task coordination, scalable orchestration, fault tolerance, and more advanced reinforcement learning approaches. Package a reproducible physical testbed. | Demonstrate repeatable provisioning, node loss and recovery, bounded resource use, and independent reproduction of policy comparisons. |

The deterministic simulator remains an independent execution environment with versioned scenarios, explicit seeds and repeatable policy tests. Physical adapters should sit outside its event engine. Physical telemetry and simulator outputs should record their provenance and clock domain so future studies can compare them explicitly.

Propose architecture changes through the [engineering workflow](docs/development/workflow.md). Record compatibility, methodology and validation in each subsequent release.
