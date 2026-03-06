"""CLI entry point for Multi-Agent Merge Orchestrator."""

import argparse
import json
import sys
from pathlib import Path

from .core import (
    OwnershipMatrix, Worktree, topological_sort,
    predict_conflicts, execute_merge_choreography,
    generate_ownership_from_structure, create_worktree,
)


def main():
    parser = argparse.ArgumentParser(
        prog="merge-orchestrator",
        description="Conflict-free merge coordinator for parallel worktrees",
    )
    sub = parser.add_subparsers(dest="command")

    plan = sub.add_parser("plan", help="Plan merge choreography from ownership config")
    plan.add_argument("--config", required=True, help="Ownership config JSON path")
    plan.add_argument("--deps", required=True, help="Dependency graph JSON path")

    validate = sub.add_parser("validate-ownership", help="Check all files have owners")
    validate.add_argument("--config", required=True, help="Ownership config JSON path")
    validate.add_argument("--repo", default=".", help="Repository path")

    predict = sub.add_parser("predict", help="Predict conflicts between worktrees")
    predict.add_argument("--repo", default=".", help="Repository path")

    auto = sub.add_parser("auto-ownership", help="Auto-generate ownership from repo structure")
    auto.add_argument("--repo", default=".", help="Repository path")
    auto.add_argument("--agents", type=int, default=4, help="Number of agents")
    auto.add_argument("--output", default="ownership.json", help="Output path")

    sort = sub.add_parser("sort", help="Topological sort of dependency graph")
    sort.add_argument("--deps", required=True, help="Dependency graph JSON path")

    args = parser.parse_args()

    if args.command == "plan":
        config = json.loads(Path(args.config).read_text())
        deps = json.loads(Path(args.deps).read_text())
        ownership = OwnershipMatrix(config)
        merge_order = topological_sort(deps)
        print("Merge order:")
        for i, branch in enumerate(merge_order):
            owner = deps.get(branch, [])
            print(f"  {i+1}. {branch} (depends on: {owner or 'none'})")

    elif args.command == "validate-ownership":
        config = json.loads(Path(args.config).read_text())
        ownership = OwnershipMatrix(config)
        import subprocess
        result = subprocess.run(["git", "ls-files"], cwd=args.repo, capture_output=True, text=True)
        files = [f.strip() for f in result.stdout.strip().split("\n") if f.strip()]
        unowned = ownership.validate_all_files_owned(files)
        if unowned:
            print(f"WARNING: {len(unowned)} unowned files:")
            for f in unowned[:20]:
                print(f"  - {f}")
        else:
            print(f"All {len(files)} files have assigned owners.")

    elif args.command == "auto-ownership":
        ownership = generate_ownership_from_structure(Path(args.repo), args.agents)
        Path(args.output).write_text(json.dumps(ownership, indent=2))
        print(f"Generated ownership for {len(ownership)} agents -> {args.output}")

    elif args.command == "sort":
        deps = json.loads(Path(args.deps).read_text())
        order = topological_sort(deps)
        for i, branch in enumerate(order):
            print(f"  {i+1}. {branch}")

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
