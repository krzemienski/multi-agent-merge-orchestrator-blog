#!/usr/bin/env python3
"""Basic usage of multi-agent-merge-orchestrator.

Matches the companion blog post ("Multi-Agent Merge: Choreographing 35
Worktrees Without Conflict"). Loads ownership.json from this directory and
exercises the real OwnershipMatrix API.
"""
from __future__ import annotations

import json
from pathlib import Path

from multi_agent_merge_orchestrator.core import OwnershipMatrix, OwnershipViolation


def main() -> None:
    here = Path(__file__).parent
    ownership_path = here / "ownership.json"

    print("=== File Ownership Matrix ===\n")
    with ownership_path.open("r", encoding="utf-8") as f:
        raw = json.load(f)
    ownership = OwnershipMatrix(raw)

    print("Agents:")
    for agent in ownership.agents:
        patterns = ownership.ownership_map[agent]
        print(f"  {agent}: {len(patterns)} pattern(s)")
    print()

    # --- Validate a permitted write ---
    print("=== Validate permitted write ===")
    agent, target = "agent-auth-api", "src/models/user.py"
    allowed = ownership.validate(agent, target)
    print(f"{agent} -> {target}: {'ALLOWED' if allowed else 'DENIED'}\n")

    # --- Validate a forbidden write (raises) ---
    print("=== Validate forbidden write ===")
    try:
        ownership.validate_or_raise("agent-auth-api", "package.json")
        print("Unexpected: forbidden write was not blocked")
    except OwnershipViolation as exc:
        print(f"Blocked as expected:\n  {exc}\n")

    # --- Resolve owner of a shared file ---
    print("=== Resolve owner of shared file ===")
    owner = ownership.owner_of("src/types/index.ts")
    print(f"src/types/index.ts -> owner: {owner}\n")

    # --- Unowned-file scan ---
    print("=== Unowned-file scan ===")
    candidate_files = [
        "src/api/auth/login.py",
        "src/web/dashboard.tsx",
        "src/scratch/experiment.py",  # intentionally unowned
        "README.md",                   # intentionally unowned
    ]
    unowned = ownership.unowned_files(candidate_files)
    print(f"Unowned files ({len(unowned)}):")
    for f in unowned:
        print(f"  {f}")


if __name__ == "__main__":
    main()
