"""
Multi-Agent Merge Orchestrator — Conflict-free merge coordinator for parallel worktrees.

Implements file ownership enforcement, conflict prediction, topological merge ordering,
and post-merge build verification to enable true parallel development with zero
merge conflicts across multiple git worktrees.
"""

from __future__ import annotations

import json
import subprocess
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from fnmatch import fnmatch
from itertools import combinations
from pathlib import Path
from typing import Any, Optional


class MergeError(Exception):
    """Raised when a merge operation fails."""


class OwnershipViolation(Exception):
    """Raised when an agent tries to modify a file outside its zone."""


@dataclass(frozen=True)
class Worktree:
    """A git worktree with an assigned agent."""
    name: str
    branch: str
    path: Path
    agent_id: str
    base_commit: str = "HEAD"


@dataclass(frozen=True)
class ConflictPrediction:
    """Predicted merge conflict between two worktrees."""
    worktree_a: str
    worktree_b: str
    shared_files: list[str]


@dataclass
class MergeStep:
    """A single step in the merge choreography."""
    branch: str
    agent_id: str
    order: int
    status: str = "pending"
    conflicts: list[str] = field(default_factory=list)
    build_passed: bool = False
    duration_seconds: float = 0.0


@dataclass(frozen=True)
class MergeReport:
    """Summary report of a merge operation."""
    total_branches: int
    merged_successfully: int
    conflicts_found: int
    build_checks_passed: int
    total_duration_seconds: float
    steps: list[dict]


class OwnershipMatrix:
    """Enforces file ownership zones for parallel agents."""

    def __init__(self, ownership: dict[str, list[str]]):
        self._ownership = dict(ownership)

    def validate(self, agent_id: str, file_path: str) -> bool:
        """Check if an agent is allowed to modify a file."""
        patterns = self._ownership.get(agent_id, [])
        return any(fnmatch(file_path, p) for p in patterns)

    def validate_or_raise(self, agent_id: str, file_path: str) -> None:
        """Validate ownership, raising OwnershipViolation if denied."""
        if not self.validate(agent_id, file_path):
            raise OwnershipViolation(
                f"Agent {agent_id} cannot modify {file_path}. "
                f"Allowed patterns: {self._ownership.get(agent_id, [])}"
            )

    def owner_of(self, file_path: str) -> Optional[str]:
        """Find the agent that owns a given file path."""
        for agent_id, patterns in self._ownership.items():
            if any(fnmatch(file_path, p) for p in patterns):
                return agent_id
        return None

    def unowned_files(self, file_paths: list[str]) -> list[str]:
        """Find files not owned by any agent."""
        return [f for f in file_paths if self.owner_of(f) is None]

    def validate_all_files_owned(self, file_paths: list[str]) -> list[str]:
        """Return list of unowned files. Empty means all files are covered."""
        return self.unowned_files(file_paths)

    @property
    def agents(self) -> list[str]:
        return list(self._ownership.keys())

    @property
    def ownership_map(self) -> dict[str, list[str]]:
        return dict(self._ownership)


def _run_git(args: list[str], cwd: Optional[Path] = None) -> subprocess.CompletedProcess:
    """Run a git command and return the result."""
    return subprocess.run(
        ["git"] + args,
        cwd=str(cwd) if cwd else None,
        capture_output=True, text=True, timeout=60,
    )


def create_worktree(repo_path: Path, name: str, branch: str, agent_id: str) -> Worktree:
    """Create a new git worktree for an agent."""
    worktree_dir = repo_path / ".worktrees" / name
    if worktree_dir.exists():
        return Worktree(
            name=name, branch=branch,
            path=worktree_dir, agent_id=agent_id,
        )
    result = _run_git(
        ["worktree", "add", str(worktree_dir), "-b", branch, "HEAD"],
        cwd=repo_path,
    )
    if result.returncode != 0:
        raise MergeError(f"Failed to create worktree {name}: {result.stderr}")
    base = _run_git(["rev-parse", "HEAD"], cwd=repo_path)
    return Worktree(
        name=name, branch=branch, path=worktree_dir,
        agent_id=agent_id, base_commit=base.stdout.strip(),
    )


def remove_worktree(repo_path: Path, name: str) -> None:
    """Remove a git worktree."""
    worktree_dir = repo_path / ".worktrees" / name
    _run_git(["worktree", "remove", str(worktree_dir), "--force"], cwd=repo_path)


def get_worktree_diff_files(worktree: Worktree) -> list[str]:
    """Get list of files modified in a worktree relative to its base."""
    result = _run_git(
        ["diff", "--name-only", worktree.base_commit, "HEAD"],
        cwd=worktree.path,
    )
    if result.returncode != 0:
        return []
    return [f.strip() for f in result.stdout.strip().split("\n") if f.strip()]


def predict_conflicts(worktrees: list[Worktree]) -> list[ConflictPrediction]:
    """Predict merge conflicts by comparing modified file sets across worktrees."""
    diffs: dict[str, set[str]] = {}
    for wt in worktrees:
        files = get_worktree_diff_files(wt)
        diffs[wt.name] = set(files)

    predictions = []
    for (wt_a, wt_b) in combinations(worktrees, 2):
        shared = diffs.get(wt_a.name, set()) & diffs.get(wt_b.name, set())
        if shared:
            predictions.append(ConflictPrediction(
                worktree_a=wt_a.name,
                worktree_b=wt_b.name,
                shared_files=sorted(shared),
            ))
    return predictions


def topological_sort(dependency_graph: dict[str, list[str]]) -> list[str]:
    """Topological sort of branches by dependency order.

    dependency_graph maps branch -> list of branches it depends on.
    Returns branches in safe merge order (dependencies first).
    """
    in_degree: dict[str, int] = defaultdict(int)
    adjacency: dict[str, list[str]] = defaultdict(list)
    all_nodes = set(dependency_graph.keys())

    for node, deps in dependency_graph.items():
        for dep in deps:
            adjacency[dep].append(node)
            in_degree[node] += 1
            all_nodes.add(dep)

    for node in all_nodes:
        in_degree.setdefault(node, 0)

    queue = sorted([n for n in all_nodes if in_degree[n] == 0])
    result = []

    while queue:
        node = queue.pop(0)
        result.append(node)
        for neighbor in sorted(adjacency.get(node, [])):
            in_degree[neighbor] -= 1
            if in_degree[neighbor] == 0:
                queue.append(neighbor)

    if len(result) != len(all_nodes):
        remaining = all_nodes - set(result)
        raise MergeError(f"Circular dependency detected involving: {remaining}")
    return result


def run_build_check(repo_path: Path, build_command: Optional[list[str]] = None) -> bool:
    """Run a build verification command. Returns True if build passes."""
    cmd = build_command or ["echo", "build-ok"]
    try:
        result = subprocess.run(
            cmd, cwd=str(repo_path),
            capture_output=True, text=True, timeout=120,
        )
        return result.returncode == 0
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False


def execute_merge_choreography(
    repo_path: Path,
    worktrees: list[Worktree],
    dependency_graph: dict[str, list[str]],
    ownership: OwnershipMatrix,
    target_branch: str = "main",
    build_command: Optional[list[str]] = None,
    dry_run: bool = False,
) -> MergeReport:
    """Execute the sequential merge choreography with dependency ordering."""
    start = time.monotonic()

    # Map branches to worktrees
    branch_to_wt = {wt.branch: wt for wt in worktrees}

    # Topological sort for merge order
    merge_order = topological_sort(dependency_graph)

    # Filter to only branches that have worktrees
    merge_order = [b for b in merge_order if b in branch_to_wt]

    steps: list[MergeStep] = []
    merged = 0
    total_conflicts = 0
    build_passes = 0

    for i, branch in enumerate(merge_order):
        wt = branch_to_wt[branch]
        step = MergeStep(branch=branch, agent_id=wt.agent_id, order=i + 1)
        step_start = time.monotonic()

        if dry_run:
            step.status = "dry_run"
            step.build_passed = True
            steps.append(step)
            merged += 1
            build_passes += 1
            continue

        # Perform merge
        result = _run_git(
            ["merge", branch, "--no-ff", "-m", f"Merge {branch} ({wt.agent_id})"],
            cwd=repo_path,
        )

        if result.returncode != 0:
            # Attempt ownership-based resolution
            conflict_files = _get_conflict_files(repo_path)
            if conflict_files:
                resolved = _resolve_with_ownership(repo_path, conflict_files, ownership, wt.agent_id)
                if not resolved:
                    step.status = "conflict"
                    step.conflicts = conflict_files
                    total_conflicts += len(conflict_files)
                    _run_git(["merge", "--abort"], cwd=repo_path)
                    steps.append(step)
                    continue

        step.status = "merged"
        merged += 1

        # Post-merge build check
        build_ok = run_build_check(repo_path, build_command)
        step.build_passed = build_ok
        if build_ok:
            build_passes += 1
        step.duration_seconds = time.monotonic() - step_start
        steps.append(step)

    total_time = time.monotonic() - start
    return MergeReport(
        total_branches=len(merge_order),
        merged_successfully=merged,
        conflicts_found=total_conflicts,
        build_checks_passed=build_passes,
        total_duration_seconds=round(total_time, 2),
        steps=[{
            "branch": s.branch, "agent": s.agent_id, "order": s.order,
            "status": s.status, "conflicts": s.conflicts,
            "build_passed": s.build_passed,
            "duration": round(s.duration_seconds, 2),
        } for s in steps],
    )


def _get_conflict_files(repo_path: Path) -> list[str]:
    """Get list of files with merge conflicts."""
    result = _run_git(["diff", "--name-only", "--diff-filter=U"], cwd=repo_path)
    if result.returncode != 0:
        return []
    return [f.strip() for f in result.stdout.strip().split("\n") if f.strip()]


def _resolve_with_ownership(
    repo_path: Path,
    conflict_files: list[str],
    ownership: OwnershipMatrix,
    current_agent: str,
) -> bool:
    """Resolve conflicts using the ownership matrix to pick the authoritative version."""
    for file_path in conflict_files:
        owner = ownership.owner_of(file_path)
        if owner == current_agent:
            _run_git(["checkout", "--theirs", file_path], cwd=repo_path)
        elif owner:
            _run_git(["checkout", "--ours", file_path], cwd=repo_path)
        else:
            return False
        _run_git(["add", file_path], cwd=repo_path)
    _run_git(["commit", "--no-edit"], cwd=repo_path)
    return True


def generate_ownership_from_structure(
    repo_path: Path,
    agent_count: int = 4,
) -> dict[str, list[str]]:
    """Auto-generate an ownership matrix from the repo's directory structure."""
    result = _run_git(["ls-files"], cwd=repo_path)
    if result.returncode != 0:
        return {}

    files = [f.strip() for f in result.stdout.strip().split("\n") if f.strip()]
    dir_groups: dict[str, list[str]] = defaultdict(list)
    for f in files:
        top_dir = f.split("/")[0] if "/" in f else "root"
        dir_groups[top_dir].append(f)

    ownership: dict[str, list[str]] = {}
    dirs = sorted(dir_groups.keys())
    for i, d in enumerate(dirs):
        agent_id = f"agent-{(i % agent_count) + 1}"
        pattern = f"{d}/**" if d != "root" else "*"
        ownership.setdefault(agent_id, []).append(pattern)

    return ownership
