# EdgePilot development workflow

Follow [AGENTS.md](../../AGENTS.md) for repository-wide instructions. Use GitHub to track implementation, review, and delivery evidence.

## Standard lifecycle

1. **Inspect the repository.** Check the current branch, working tree, recent commits, repository instructions, code, tests, project configuration, and available CI.
2. **Define the scope.** Identify the requested outcome, affected components, authorized deliverables, and scope limits.
3. **Review applicable ADRs.** Trace architectural requirements to the [decision records](../decisions/) and confirm their status.
4. **Identify ambiguities and blockers.** Record assumptions and missing decisions. Escalate conflicts or changes to architectural contracts to the project owner. Proceed with independent work that remains in scope.
5. **Set acceptance criteria.** Describe observable behavior, key failure cases, and how each criterion will be verified.
6. **Implement the smallest coherent change.** Reuse existing components, preserve supported behavior, and keep unrelated edits out of the diff.
7. **Add or update tests.** Cover changed behavior and likely regressions at the appropriate unit, integration, or system level. Use deterministic scenarios for simulation checks.
8. **Run lint, formatting checks, and tests.** Use the supported Python 3.11 environment and repository configuration. Record commands, outcomes, and any checks that could not run.
9. **Review the diff.** Check status and whitespace, and inspect untracked deliverables directly. Verify scope, behavior, test evidence, documentation, and secret handling. Obtain independent review for architectural or other high-impact changes.
10. **Obtain human approval.** Present the diff, acceptance evidence, review findings, and outstanding risks. The project owner approves the changes before delivery.
11. **Commit and push authorized changes.** Use a focused branch and descriptive commit messages. Open or update a pull request when authorized. Include scope, acceptance criteria, verification, and relevant ADRs. Leave the merge decision to the owner.
12. **Validate GitHub Actions.** Check the workflows configured for the pushed revision and investigate failures. If workflows are absent or unavailable, record that status and retain local evidence.
13. **Update documentation and progress evidence.** Report the verified behavior, revision or pull request, validation results, remaining work, and decision status. Update affected documentation within the authorized scope.

## Local verification

Use the existing project environment. With the development dependencies already provisioned, run these commands from the repository root.

```sh
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pytest
git diff --check
git diff --cached --check
git status --short
```

Use targeted tests during implementation and run the relevant suite before review. Ordinary `git diff` omits untracked files. Read each new file and check its whitespace explicitly before reporting the result.

## Parallel work and independent review

Assign each parallel implementation agent a bounded scope, a base revision, and clear file ownership. Use separate branches and isolated worktrees for concurrent edits. The primary implementation agent coordinates overlap, reviews the combined diff, and reruns integration checks after combining authorized changes. Bring conflicts over behavior or scope to the owner.

Give an independent reviewer the diff, acceptance criteria, and relevant ADRs. Copilot or an optional external reviewer can review for correctness, boundary violations, and missing coverage. Record findings and their disposition. Human approval remains the delivery gate.

## Dependencies and architecture

Justify each dependency change in terms of the problem it solves and the trade-offs it introduces, including compatibility, maintenance, licensing, and security. Seek owner approval for additions or upgrades. When a dependency change is authorized, update project metadata and the uv lockfile together and verify resolution with Python 3.11.

For architectural changes, document the context, alternatives, decision, consequences, and validation in an ADR proposal. Link affected work to the proposal. Obtain an explicit owner decision before treating the proposal as a contract. Refer conflicting ADRs to the owner and record the approved resolution in the decision history.

## Production and research readiness

Before claiming readiness, require evidence appropriate to the delivered scope. Check invalid configuration, failure handling, resource cleanup, observability, and secure configuration where the feature exposes those concerns. Verify an end-to-end scenario in the supported environment when one exists. Document operational limits and unverified behavior.

For experiment claims, preserve the scenario configuration, seeds, code revision, comparison methodology, and measured outputs. Report limitations and distinguish planned work, implemented behavior, locally verified behavior, and CI-verified behavior in progress updates.
