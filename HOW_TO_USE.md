# How to use AI-OS

AI-OS is a local-first control plane for AI-native software engineering. It gives AI agents a bounded role, structured context, an expected artifact, and a human completion gate. The current build is a working MVP foundation—not a claim that all enterprise integrations are complete.

## 1. Start it

This project deliberately uses only Python's standard library. Python 3.10+ is sufficient.

```powershell
cd "C:\Users\teljo\Projects\AI-native software engineering platform"
python server.py
```

Open [http://127.0.0.1:8080](http://127.0.0.1:8080). The first launch creates `.ai-os/workspace.json`, the durable local system of record. Do not hand-edit this file while the server is running.

To stop the app, press `Ctrl+C` in the terminal. To run it on another port:

```powershell
python server.py --port 8090
```

## 2. Work the governed lifecycle

1. Create a project from a concrete outcome, user/problem, constraints, and measurable success condition.
2. Start at **Stage 0 — Vision & Product Definition**. The app builds a focused context package and assigns the relevant specialist roles.
3. Read the generated evidence draft. It is deliberately labelled as review evidence; an agent cannot mark its own work complete.
4. Use **Human gate** to accept or reject the stage, adding your name and decision note. Accepting a stage unlocks the next one.
5. Record requirements, decisions, contracts, learnings, and assumptions in **Knowledge Engine**. Use a context query before running work so you can see what the agent receives.
6. Register delivery, security, cost, or architecture uncertainty in the **Risk register**. Every risk has probability, impact, owner, and mitigation.
7. Repeat through Stage 15. The audit ledger and token/cost counters make decisions and operational history inspectable.

The lifecycle is intentionally sequential in this MVP. That makes governance predictable first; dependency-graph scheduling and safely parallel phases are the next logical extension.

## 3. Use a real model provider (optional)

Without configuration, AI-OS uses `local-planning`: a deterministic offline provider that creates a useful review template and never sends your project data anywhere.

To use a compatible model gateway, set all three variables before starting the server:

```powershell
$env:AI_OS_LLM_BASE_URL = "https://your-gateway.example/v1"
$env:AI_OS_LLM_API_KEY = "your-api-key"
$env:AI_OS_LLM_MODEL = "your-model-name"
python server.py
```

The adapter uses the OpenAI-compatible Chat Completions shape. It is intentionally isolated in [providers.py](providers.py), so adding Anthropic, Google, local-model, or queue-backed adapters does not alter the lifecycle kernel.

Treat API keys as secrets: set them in the shell or a secret manager, never in source code or `.ai-os/workspace.json`.

## 4. Verify the MVP

```powershell
python -m unittest discover -s tests -v
```

The tests verify the most important control: a downstream phase cannot begin until the prior phase has been explicitly accepted by a human, as well as durable knowledge and bounded context retrieval.

## 5. Add a plugin

Plugins are JSON manifests in `plugins/`. Restart the server after adding or changing a manifest. The included [core-engineering.json](plugins/core-engineering.json) demonstrates the smallest viable contract.

In the next implementation slice, plugins should execute sandboxed validators, contribute phase templates, model adapters, CI checks, and repository integrations. Do not run arbitrary plugin code in the current process until a permission model and sandbox boundary exist.

## 6. API quick reference

The dashboard calls the same local JSON API, so it is easy to integrate another UI later.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/projects` | Workspace, project summaries, plugins, provider |
| `POST` | `/api/projects` | Create a project with `name` and `brief` |
| `GET` | `/api/projects/{id}` | Complete durable project state |
| `POST` | `/api/projects/{id}/brief` | Version a new product brief |
| `POST` | `/api/projects/{id}/knowledge` | Add a structured knowledge object |
| `GET` | `/api/projects/{id}/context?q=…` | Build a minimum relevant context package |
| `POST` | `/api/projects/{id}/phases/run` | Run a ready phase; JSON body `{ "phase_id": "vision" }` |
| `POST` | `/api/projects/{id}/phases/gate` | Human acceptance/rejection decision |
| `POST` | `/api/projects/{id}/risks` | Register a risk |

## Operating rules

- Knowledge, not chat history, is the project memory.
- Agents draft; named humans decide gates.
- Every phase keeps its context identifiers, evidence, review decision, and timestamp.
- Risks and provider failures remain visible evidence; they are not silently suppressed.
- Local project state belongs under `.ai-os/` and is ignored by Git by default. Back it up or replace it with a transactional database before collaborating across machines.
