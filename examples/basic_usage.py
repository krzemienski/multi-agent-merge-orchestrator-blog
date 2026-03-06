#!/usr/bin/env python3
"""Basic usage of multi-agent-merge-orchestrator.

Demonstrates conflict-free merging for parallel worktrees:
1. Define file ownership matrix with glob patterns
2. Register worktrees with their changed files
3. Predict conflicts before merging
4. Execute topologically-sorted merge choreography
5. Auto-generate ownership from project structure
"""

from multi_agent_merge_orchestrator.core import (
    OwnershipMatrix,
    Worktree,
    execute_merge_choreography,
    generate_ownership_from_structure,
    predict_conflicts,
    topological_sort,
)


def main() -> None:
    # --- 1. Define file ownership matrix ---
    print("=== File Ownership Matrix ===\n")

    ownership = OwnershipMatrix()
    ownership.assign("agent-api", [
        "src/api/**/*.py",
        "src/models/*.py",
    ])
    ownership.assign("agent-ui", [
        "src/components/**/*.tsx",
        "src/styles/**/*.css",
    ])
    ownership.assign("agent-infra", [
        "docker/**",
        "terraform/**",
        "*.yml",
    ])
    ownership.assign("agent-docs", [
        "docs/**/*.md",
        "README.md",
    ])

    print("Ownership assignments:")
    for agent, patterns in ownership.assignments.items():
        print(f"  {agent}: {patterns}")

    # Test ownership resolution
    test_files = [
        "src/api/routes/auth.py",
        "src/components/Header.tsx",
        "docker/Dockerfile",
        "README.md",
        "src/shared/utils.py",  # unowned
    ]
    print("\nFile -> Owner resolution:")
    for f in test_files:
        owner = ownership.resolve(f)
        print(f"  {f} -> {owner or 'UNOWNED'}")

    # --- 2. Register worktrees with changes ---
    print("\n=== Worktrees ===\n")

    worktrees = [
        Worktree(
            name="agent-api",
            branch="feat/auth-endpoints",
            changed_files=[
                "src/api/routes/auth.py",
                "src/api/routes/users.py",
                "src/models/user.py",
            ],
        ),
        Worktree(
            name="agent-ui",
            branch="feat/login-page",
            changed_files=[
                "src/components/LoginForm.tsx",
                "src/components/Header.tsx",
                "src/styles/login.css",
            ],
            depends_on=["agent-api"],  # UI depends on API types
        ),
        Worktree(
            name="agent-infra",
            branch="feat/docker-compose",
            changed_files=[
                "docker/Dockerfile",
                "docker/docker-compose.yml",
                "ci.yml",
            ],
        ),
        Worktree(
            name="agent-docs",
            branch="feat/api-docs",
            changed_files=[
                "docs/api/auth.md",
                "docs/api/users.md",
                "README.md",
            ],
            depends_on=["agent-api"],  # Docs depend on API being merged first
        ),
    ]

    for wt in worktrees:
        deps = f" (depends: {wt.depends_on})" if wt.depends_on else ""
        print(f"  {wt.name} [{wt.branch}]: {len(wt.changed_files)} files{deps}")

    # --- 3. Predict conflicts ---
    print("\n=== Conflict Prediction ===\n")

    conflicts = predict_conflicts(worktrees, ownership)
    if conflicts:
        for c in conflicts:
            print(f"  CONFLICT: {c.file} claimed by {c.claimants}")
    else:
        print("  No conflicts predicted — ownership matrix is clean.")

    # --- 4. Topological sort for merge order ---
    print("\n=== Merge Order (Topological Sort) ===\n")

    merge_order = topological_sort(worktrees)
    for i, name in enumerate(merge_order, 1):
        print(f"  {i}. {name}")

    # --- 5. Execute merge choreography ---
    print("\n=== Merge Choreography ===\n")

    report = execute_merge_choreography(
        worktrees=worktrees,
        ownership=ownership,
        target_branch="main",
        dry_run=True,
    )
    print(f"Merge steps: {len(report.steps)}")
    for step in report.steps:
        print(f"  [{step.status}] {step.worktree} -> {step.target}: {step.description}")
    print(f"\nConflicts resolved: {report.conflicts_resolved}")
    print(f"Total files merged: {report.total_files}")

    # --- 6. Auto-generate ownership from structure ---
    print("\n=== Auto-Generated Ownership ===\n")

    auto_ownership = generate_ownership_from_structure(
        project_root=".",
        agent_names=["backend", "frontend", "devops"],
    )
    for agent, patterns in auto_ownership.assignments.items():
        print(f"  {agent}: {patterns}")


if __name__ == "__main__":
    main()
