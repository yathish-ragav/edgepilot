# ADR-013 · Research console modular monolith

**Status** — Accepted by the project owner within the verified EP-016 trusted-local, single-API, single-operator scope.

## Context

EP-016 exposes the existing deterministic simulator and its offline evidence in a local research workspace. The service must preserve the CLI, simulator contracts, safety masks, reward, and energy methodology. Simulation CPU work runs outside the HTTP request path.

## Decision

A versioned FastAPI adapter validates console inputs and delegates generation, execution, inference, metrics, and energy to existing research entry points. SQLAlchemy is the persistence boundary. React and TypeScript render API-provided evidence. Vite builds the application and Plotly displays recorded observations. Docker Compose is the local integration target on Linux x86-64. The browser reaches the API through a same-origin reverse proxy.

The API process owns a dispatcher thread. PostgreSQL elects one dispatcher per database. Each claimed run starts one disposable Python subprocess with a wall-clock budget, including interpreter startup. The dispatcher terminates and reaps the subprocess on timeout or orderly shutdown. The child also sets its own time limit for parent loss. Requests can configure at most 256 tasks, 16 destinations, and 64 directional routes per run, with a 256 KiB ingress limit. Only one simulation executes concurrently in the supported single-API topology.

Inference accepts only a server-configured CPU checkpoint identity for each DQN policy. The implementation hashes the exact bytes before weight-only loading and records the model metadata after successful inference. Full training stays in the offline CLI. The EP-015 view reads versioned report projections under an operator-mounted read-only directory. Public identifiers map to the frozen selection and have no path semantics.

## Alternatives and consequences

Synchronous execution would delay API responses and offer weaker timeout control. A distributed task system could serve a higher workload at the cost of additional runtime infrastructure and recovery semantics. A subprocess adds startup latency, particularly when loading PyTorch, and gives each job a time-bounded process boundary. The child runs in the API service environment and provides no security isolation guarantee.

FastAPI and Pydantic provide HTTP validation and OpenAPI. Uvicorn provides ASGI serving. React and Vite supply the typed UI build. Plotly’s basic bundle provides bar and line charts. These direct dependencies are permissively licensed and increase maintenance and container build time. The Python and npm locks record the resolved environment. Browser tests use Playwright and unit tests use Node’s built-in runner.

The web proxy is bound to loopback, with no published API or database host ports. Independent review found that the API lacks authentication and authorization. EP-017 gates public deployment on access control, isolation, artifact integrity, retention, and resource-abuse protections.

## Validation

Validate explicit local, edge and cloud execution through the browser and PostgreSQL. Verify the CLI hash, typed input rejection, timeout, trusted checkpoint identity, and restart behavior. Compare the rendered EP-015 summaries with the original export.
