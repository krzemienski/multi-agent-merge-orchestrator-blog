# Multi-Agent Merge Orchestrator

> Systematic file ownership and sequential merge choreography enables true parallel development without merge chaos.

12 AI agents. 35 git worktrees. A codebase being modified in 35 places simultaneously. The merge took 90 seconds with zero conflicts. This orchestrator enforces a strict file ownership matrix at task-assignment time, predicts conflicts before work begins, and runs a dependency-aware sequential merge with build verification after each integration step.

## Architecture

```mermaid
graph TD
    M[main branch] --> W1[worktree-1<br/>API]
    M --> W2[worktree-2<br/>Auth]
    M --> W3[worktree-3<br/>UI]
    M --> W4[worktree-4<br/>Layout]
    M --> W5[worktree 5-35<br/>...]
    W1 --> OWN[Ownership<br/>Validator]
    W2 --> OWN
    W3 --> OWN
    W4 --> OWN
    W5 --> OWN
    OWN --> CP[Conflict<br/>Predictor]
    CP --> MR[Sequential Merge<br/>Topological Order]
    MR --> V[Build Verify<br/>After Each Merge]
    V --> M2[main updated]
```

## Quick Start

```bash
pip install -e .
merge-orchestrator plan --ownership ownership.json --repo .
merge-orchestrator merge --order topological --verify-each
```

## Usage

```python
from multi_agent_merge_orchestrator.core import (
    OwnershipMatrix, ConflictPredictor, MergeChoreographer
)

# Define file ownership
ownership = OwnershipMatrix({
    "agent-1": ["src/api/**", "src/models/**"],
    "agent-2": ["src/auth/**", "src/middleware/**"],
    "agent-3": ["src/components/ui/**"],
    "agent-4": ["src/components/layout/**"],
    "agent-5": ["src/styles/**", "tailwind.config.ts"],
})

# Validate before assigning work
ownership.validate("agent-3", "src/components/ui/Button.tsx")  # OK
ownership.validate("agent-3", "src/styles/globals.css")        # Raises OwnershipViolation

# Predict conflicts across worktrees
predictor = ConflictPredictor(repo_path=".")
conflicts = predictor.predict(worktrees)
# Returns: [("agent-1", "agent-6", {"package.json"})]

# Execute merge in dependency order
choreographer = MergeChoreographer(
    ownership=ownership,
    dependency_graph=dep_graph,
    verify_after_each=True,
)
result = choreographer.merge_all(worktrees)
print(f"Merged {result.branch_count} branches in {result.duration_seconds:.0f}s")
print(f"Conflicts: {result.conflict_count}")
```

## Key Numbers

| Approach | Conflicts | Merge Time | Manual Resolution |
|----------|-----------|------------|-------------------|
| Naive parallel | 23 | 3+ hours | Hours of untangling |
| Ownership + choreography | 0 | 90 seconds | None |

## From the Blog

This is the companion repo for [Agentic Development #16: 35 Worktrees, 12 Agents, Zero Merge Conflicts](https://agenticdevelopment.com/posts/post-16-multi-agent-merge-orchestration).

## License

MIT
