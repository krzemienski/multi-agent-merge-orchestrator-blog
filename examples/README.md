# Examples

Real input files you can feed to the orchestrator to reproduce the scenario
described in the companion blog post ("Multi-Agent Merge: Choreographing 35
Worktrees Without Conflict").

## Files

| File | Purpose |
|---|---|
| `ownership.json` | File ownership matrix assigning glob patterns to agents. The core primitive — no agent may modify a file outside its zone. |
| `deps.json` | Per-agent dependency manifest. Feature agents declare additions; the integrator agent consumes this to assemble `package.json`. |
| `basic_usage.py` | Minimal Python example driving `OwnershipMatrix` from `multi_agent_merge_orchestrator.core`. |

## Reproducing the scenario

```bash
# Install the orchestrator (editable, from the parent dir)
pip install -e ..

# Validate the ownership matrix — confirms no unowned files in a given repo
merge-orchestrator validate-ownership --config ownership.json --repo .

# Generate a merge plan — shows the dependency layers and integration points
merge-orchestrator plan --config ownership.json --deps deps.json

# Or run the Python API directly
python basic_usage.py
```

## The scenario

35 worktrees building one feature across four agent roles (auth-api, media-api,
ios, web) plus a dedicated integrator that owns shared files (`package.json`,
`src/types/index.ts`, `src/routes/index.ts`, `tsconfig.json`, CI config).

The ownership matrix prevents intentional overlap. Feature agents declare
dependency additions via `deps.json` rather than touching `package.json`
directly — the integrator assembles shared config after feature agents finish.

See the blog post for full context on why file ownership prevents conflicts
that git-level merge strategies only detect after the fact.
