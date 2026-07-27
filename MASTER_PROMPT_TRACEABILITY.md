# Master-prompt traceability

This implementation uses the supplied AI-OS master prompt as a product architecture, not as a request to produce superficial scaffolding. The table makes the current scope explicit.

| Master-prompt objective | MVP implementation |
| --- | --- |
| AI agents as primary engineers; humans as reviewers | Specialist agent catalog plus mandatory named human completion gates |
| No implicit conversational memory | Versioned structured knowledge objects and persisted project brief |
| Layered, modular platform | Project Kernel, Knowledge/Context Engine, Orchestrator, Provider, Governance, Plugin boundaries |
| Dynamic minimum context | Scored knowledge retrieval plus one-hop relationship traversal and a token budget |
| Deterministic phases | All 16 requested stages, ordered and unlocked only by accepted gates |
| Quality and traceability | Agent evidence, gate note/reviewer, timestamps, activity ledger, risks |
| Cost/token intelligence | Per-run estimated/actual token counters and visible project totals |
| Plugin extensibility | Discoverable, declarative plugin manifests and a documented safe next step |
| Provider neutrality | Offline deterministic provider and an OpenAI-compatible adapter behind one protocol |
| Continuous learning | Structured `learning` knowledge type, audit history, and an explicit extension path |

The items not yet implemented are documented in [ARCHITECTURE.md](ARCHITECTURE.md), rather than being implied by UI labels. This preserves the central AI-OS principle: no undocumented behavior and no hidden knowledge.
