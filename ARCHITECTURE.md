# AI-OS MVP architecture

The platform is built as a small but real control plane whose contracts map directly to the master prompt's operating-system model.

```mermaid
flowchart TB
  Human["Human architect / reviewer"] --> UX["Browser dashboard"]
  UX --> API["Local control-plane API"]
  API --> Kernel["Project Kernel\nstate · phases · audit ledger"]
  Kernel --> Knowledge["Knowledge Engine\nobjects · links · context"]
  Kernel --> Orchestrator["Agent Orchestrator\nroles · bounded task · evidence"]
  Orchestrator --> Provider["Provider Adapter\nlocal or OpenAI-compatible"]
  Orchestrator --> Quality["Human completion gate"]
  Kernel --> Governance["Risk + cost metrics"]
  Plugin["Plugin manifests"] --> Kernel
```

## Deliberate boundaries

| Bounded context | Current responsibility | Stable contract |
| --- | --- | --- |
| Project Kernel | Project state, lifecycle order, activities, recovery boundary | `AIOSStore` methods in [server.py](server.py) |
| Knowledge Engine | Versioned requirements, decisions, contracts, learnings, linked context | Knowledge object with ID, owner, version, status, confidence, history timestamps, links |
| Context Engine | Minimum relevant context plus one-hop relationships | `GET /api/projects/{id}/context` |
| Agent Orchestrator | Specialist roles, task, context IDs, evidence output, token estimates | `run_phase()` and persisted run record |
| Quality/Governance | Named human gate, risk registry, audit trail | `gate_phase()` and `add_risk()` |
| Provider Layer | A narrow model completion interface | `LLMProvider.complete(system, task)` in [providers.py](providers.py) |
| Plugin Layer | Discover declarative contributions only | JSON manifests under `plugins/` |

## What is intentionally not claimed yet

This MVP does not yet supply enterprise identity, multi-user concurrency, a transactional database, repository checkout/sandbox execution, background job queues, vector search, production authorization, isolated executable plugins, or CI/CD connectors. Those are production milestones, not missing hidden behavior.

The implementation is nevertheless ready to evolve in the right direction: state access is concentrated in `AIOSStore`, model integration is isolated in a provider adapter, and the HTTP API is separate from the dashboard. The first production migration should replace `.ai-os/workspace.json` with PostgreSQL plus an append-only event store, then move phase runs to a queue with worker isolation.
