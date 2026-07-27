"""AI-OS: a local-first control plane for governed AI software engineering.

Run with: python server.py
Then open http://127.0.0.1:8080
"""

from __future__ import annotations

import argparse
import copy
import json
import threading
import uuid
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from providers import LLMProvider, configured_provider

ROOT = Path(__file__).resolve().parent
STATIC_DIR = ROOT / "static"
DATA_FILE = ROOT / ".ai-os" / "workspace.json"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


AGENTS = [
    {"id": "product_manager", "name": "Product Manager", "focus": "outcomes, personas, and acceptance criteria"},
    {"id": "business_analyst", "name": "Business Analyst", "focus": "processes, rules, and assumptions"},
    {"id": "chief_architect", "name": "Chief Architect", "focus": "boundaries, contracts, and trade-offs"},
    {"id": "engineering_lead", "name": "Engineering Lead", "focus": "implementation strategy and delivery"},
    {"id": "security_engineer", "name": "Security Engineer", "focus": "threats, controls, and evidence"},
    {"id": "qa_engineer", "name": "QA Engineer", "focus": "test strategy and acceptance evidence"},
    {"id": "technical_writer", "name": "Technical Writer", "focus": "clear, living documentation"},
    {"id": "release_manager", "name": "Release Manager", "focus": "rollback, readiness, and release evidence"},
]


PHASE_TEMPLATES = [
    ("vision", "Stage 0 — Vision & Product Definition", ["product_manager", "business_analyst"], "Vision, goals, personas, KPIs, and constraints"),
    ("business_architecture", "Stage 1 — Business Architecture", ["business_analyst", "product_manager"], "Capabilities, user flows, and business rules"),
    ("domain_model", "Stage 2 — Domain Modeling", ["business_analyst", "chief_architect"], "Domain entities, events, relations, and vocabulary"),
    ("system_architecture", "Stage 3 — System Architecture", ["chief_architect", "security_engineer"], "Boundaries, components, interfaces, and quality attributes"),
    ("knowledge_architecture", "Stage 4 — Knowledge Architecture", ["chief_architect", "technical_writer"], "Knowledge objects, graph links, context policy, and provenance"),
    ("module_design", "Stage 5 — Module Design", ["chief_architect", "engineering_lead"], "Bounded contexts, APIs, events, contracts, and failure modes"),
    ("data_architecture", "Stage 6 — Data Architecture", ["chief_architect", "security_engineer"], "Schemas, retention, access control, and migration strategy"),
    ("orchestration", "Stage 7 — AI Orchestration Design", ["chief_architect", "engineering_lead"], "Agent roles, context budgets, workflows, escalation, and auditability"),
    ("execution_framework", "Stage 8 — Execution Framework", ["engineering_lead", "qa_engineer"], "Deterministic phases, gates, evidence, and rollback plans"),
    ("plugin_framework", "Stage 9 — Plugin Framework", ["chief_architect", "engineering_lead"], "Plugin contracts, discovery, permissions, and validators"),
    ("mvp_roadmap", "Stage 10 — MVP Roadmap", ["product_manager", "engineering_lead"], "Prioritized increments, milestones, dependencies, and measures"),
    ("production_architecture", "Stage 11 — Production Architecture", ["chief_architect", "release_manager"], "Reliability, observability, scaling, and recovery design"),
    ("enterprise_features", "Stage 12 — Enterprise Features", ["security_engineer", "product_manager"], "Governance, tenancy, RBAC, compliance, and integrations"),
    ("learning_system", "Stage 13 — Continuous Learning", ["engineering_lead", "product_manager"], "Learning records, feedback loops, cost insights, and reusable practices"),
    ("documentation", "Stage 14 — Documentation", ["technical_writer", "qa_engineer"], "Operator, contributor, API, and architecture documentation"),
    ("implementation_plan", "Stage 15 — Implementation Planning", ["engineering_lead", "release_manager"], "Delivery slices, verification, owners, release and rollback plans"),
]


def build_phases() -> list[dict]:
    phases = []
    for index, (phase_id, title, agent_ids, deliverable) in enumerate(PHASE_TEMPLATES):
        phases.append(
            {
                "id": phase_id,
                "title": title,
                "order": index,
                "status": "ready" if index == 0 else "blocked",
                "agent_ids": agent_ids,
                "deliverable": deliverable,
                "acceptance_criteria": [
                    "Knowledge objects are versioned and linked to their source requirement.",
                    "Dependencies, decisions, assumptions, and risks are recorded.",
                    "Required specialist review evidence is attached.",
                    "A human has explicitly accepted the completion gate.",
                ],
                "evidence": [],
                "gate": {"status": "pending", "reviewer": None, "note": None, "updated_at": None},
            }
        )
    return phases


def seed_project() -> dict:
    project_id = new_id("project")
    now = utc_now()
    project = {
        "id": project_id,
        "name": "AI-OS Foundation",
        "brief": "A governed, provider-neutral operating system for AI-native software engineering.",
        "status": "active",
        "created_at": now,
        "updated_at": now,
        "phases": build_phases(),
        "knowledge": [],
        "risks": [],
        "runs": [],
        "activity": [],
        "metrics": {"estimated_tokens": 0, "actual_tokens": 0, "estimated_cost_usd": 0, "actual_cost_usd": 0, "review_iterations": 0},
    }
    add_seed_knowledge(project)
    return project


def add_seed_knowledge(project: dict) -> None:
    now = utc_now()
    records = [
        ("vision", "Vision", "Enable people and engineering organizations to direct AI agents with world-class engineering discipline.", "product", []),
        ("principle_context", "Context-first", "Agents use minimum relevant, structured knowledge; conversations are never the system of record.", "principle", ["vision"]),
        ("principle_governance", "Human-gated governance", "Agents can recommend and execute bounded work, while humans accept material decisions and release gates.", "principle", ["vision"]),
        ("architecture_kernel", "Project Kernel", "Owns durable project state, phase ordering, events, and recovery boundaries.", "module", ["principle_context", "principle_governance"]),
        ("architecture_knowledge", "Knowledge Engine", "Owns versioned requirements, decisions, contracts, relationships, risks, and learnings.", "module", ["architecture_kernel", "principle_context"]),
        ("architecture_orchestration", "Agent Orchestrator", "Assigns specialist agents a bounded task, context, expected evidence, and a completion gate.", "module", ["architecture_kernel", "architecture_knowledge"]),
    ]
    for knowledge_id, title, content, kind, links in records:
        project["knowledge"].append(
            {
                "id": knowledge_id,
                "title": title,
                "content": content,
                "kind": kind,
                "status": "validated",
                "owner": "system",
                "version": 1,
                "confidence": 0.92,
                "links": links,
                "created_at": now,
                "updated_at": now,
            }
        )


class AIOSStore:
    """Thread-safe, append-friendly workspace store for a local MVP."""

    def __init__(self, path: Path, provider: LLMProvider | None = None):
        self.path = path
        self.provider = provider or configured_provider()
        self.lock = threading.RLock()

    def _read(self) -> dict:
        if not self.path.exists():
            return {"schema_version": 1, "projects": [], "plugins": self._discover_plugins()}
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _write(self, state: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(state, indent=2), encoding="utf-8")
        temporary.replace(self.path)

    def _discover_plugins(self) -> list[dict]:
        plugins = []
        for manifest in sorted((ROOT / "plugins").glob("*.json")) if (ROOT / "plugins").exists() else []:
            try:
                plugins.append(json.loads(manifest.read_text(encoding="utf-8")))
            except json.JSONDecodeError:
                continue
        return plugins

    def bootstrap(self) -> None:
        with self.lock:
            state = self._read()
            state["plugins"] = self._discover_plugins()
            if not state["projects"]:
                project = seed_project()
                project["activity"].append(self._event("project_bootstrapped", "Starter project created with its initial knowledge graph."))
                state["projects"].append(project)
            self._write(state)

    def snapshot(self) -> dict:
        with self.lock:
            state = self._read()
            return {"projects": [self._summary(project) for project in state["projects"]], "plugins": state.get("plugins", []), "provider": self.provider.name}

    def project(self, project_id: str) -> dict:
        with self.lock:
            return copy.deepcopy(self._find(self._read(), project_id))

    def create_project(self, name: str, brief: str) -> dict:
        name = name.strip()
        if not name:
            raise ValueError("A project name is required.")
        with self.lock:
            state = self._read()
            project = seed_project()
            project["name"] = name
            project["brief"] = brief.strip() or project["brief"]
            project["knowledge"] = []
            self._record_brief(project, project["brief"], "human")
            project["activity"].append(self._event("project_created", f"Project '{name}' created."))
            state["projects"].append(project)
            self._write(state)
            return copy.deepcopy(project)

    def update_brief(self, project_id: str, brief: str) -> dict:
        if not brief.strip():
            raise ValueError("A product brief is required.")
        with self.lock:
            state = self._read()
            project = self._find(state, project_id)
            project["brief"] = brief.strip()
            self._record_brief(project, project["brief"], "human")
            project["activity"].append(self._event("brief_recorded", "Product brief captured as versioned project knowledge."))
            self._touch(project)
            self._write(state)
            return copy.deepcopy(project)

    def add_knowledge(self, project_id: str, payload: dict) -> dict:
        title = str(payload.get("title", "")).strip()
        content = str(payload.get("content", "")).strip()
        if not title or not content:
            raise ValueError("Knowledge needs both a title and content.")
        with self.lock:
            state = self._read()
            project = self._find(state, project_id)
            known_ids = {item["id"] for item in project["knowledge"]}
            links = [link for link in payload.get("links", []) if link in known_ids]
            record = {
                "id": new_id("knowledge"),
                "title": title,
                "content": content,
                "kind": str(payload.get("kind", "note")),
                "status": "draft",
                "owner": str(payload.get("owner", "human")),
                "version": 1,
                "confidence": float(payload.get("confidence", 0.7)),
                "links": links,
                "created_at": utc_now(),
                "updated_at": utc_now(),
            }
            project["knowledge"].append(record)
            project["activity"].append(self._event("knowledge_added", f"Knowledge object '{title}' added."))
            self._touch(project)
            self._write(state)
            return copy.deepcopy(record)

    def context(self, project_id: str, query: str, budget: int = 6) -> dict:
        project = self.project(project_id)
        terms = {term.lower() for term in query.split() if len(term) > 2}
        records = project["knowledge"]
        rank = lambda item: sum(term in (item["title"] + " " + item["content"]).lower() for term in terms) + len(item["links"]) * 0.15
        roots = sorted(records, key=rank, reverse=True)[: max(1, min(budget, 3))]
        selected = {item["id"]: item for item in roots}
        for item in roots:
            for linked_id in item["links"]:
                linked = next((candidate for candidate in records if candidate["id"] == linked_id), None)
                if linked and len(selected) < budget:
                    selected[linked_id] = linked
        ordered = sorted(selected.values(), key=rank, reverse=True)
        return {"query": query, "token_budget": budget * 280, "items": ordered, "policy": "Minimum relevant knowledge with one-hop traceable relationships."}

    def run_phase(self, project_id: str, phase_id: str) -> dict:
        with self.lock:
            state = self._read()
            project = self._find(state, project_id)
            phase = self._phase(project, phase_id)
            blockers = self._blockers(project, phase)
            if blockers:
                return {"status": "blocked", "blockers": blockers, "phase": copy.deepcopy(phase)}
            if phase["status"] not in {"ready", "rejected"}:
                raise ValueError("Only a ready or rejected phase can be started.")

            phase["status"] = "in_review"
            context = self.context(project_id, f"{phase['title']} {project['brief']}", budget=6)
            specialist_names = ", ".join(self._agent(agent_id)["name"] for agent_id in phase["agent_ids"])
            system = (
                "You are a specialist AI agent in a governed software-engineering platform. "
                "Do not claim work is complete. Produce a concise, reviewable draft; identify "
                "assumptions, risks, contracts, dependencies, and evidence still needed."
            )
            task = (
                f"Project: {project['name']}\nBrief: {project['brief']}\nPhase: {phase['title']}\n"
                f"Assigned roles: {specialist_names}\nExpected deliverable: {phase['deliverable']}\n"
                f"Relevant knowledge: {', '.join(item['title'] for item in context['items'])}"
            )
            try:
                artifact = self.provider.complete(system, task)
                provider_status = "completed"
            except RuntimeError as exc:
                artifact = f"Provider error captured for review: {exc}"
                provider_status = "provider_error"
            estimated_tokens = 850 + len(context["items"]) * 180
            actual_tokens = max(150, len(artifact) // 4)
            run = {
                "id": new_id("run"),
                "phase_id": phase_id,
                "agent_ids": phase["agent_ids"],
                "provider": self.provider.name,
                "status": provider_status,
                "started_at": utc_now(),
                "completed_at": utc_now(),
                "context_ids": [item["id"] for item in context["items"]],
                "artifact": artifact,
                "estimated_tokens": estimated_tokens,
                "actual_tokens": actual_tokens,
            }
            phase["evidence"].append({"run_id": run["id"], "kind": "agent_draft", "summary": "Agent-generated review draft is attached.", "created_at": utc_now()})
            project["runs"].append(run)
            project["metrics"]["estimated_tokens"] += estimated_tokens
            project["metrics"]["actual_tokens"] += actual_tokens
            project["metrics"]["estimated_cost_usd"] = round(project["metrics"]["estimated_tokens"] / 1_000_000 * 3, 4)
            project["metrics"]["actual_cost_usd"] = round(project["metrics"]["actual_tokens"] / 1_000_000 * 3, 4)
            project["activity"].append(self._event("phase_run", f"{phase['title']} sent to {specialist_names} via {self.provider.name}."))
            self._touch(project)
            self._write(state)
            return {"status": "in_review", "phase": copy.deepcopy(phase), "run": copy.deepcopy(run)}

    def gate_phase(self, project_id: str, phase_id: str, decision: str, reviewer: str, note: str) -> dict:
        if decision not in {"accepted", "rejected"}:
            raise ValueError("Gate decision must be accepted or rejected.")
        if not reviewer.strip():
            raise ValueError("A named human reviewer is required for a gate decision.")
        with self.lock:
            state = self._read()
            project = self._find(state, project_id)
            phase = self._phase(project, phase_id)
            if phase["status"] != "in_review":
                raise ValueError("A phase must be in review before its gate can be decided.")
            phase["status"] = "accepted" if decision == "accepted" else "rejected"
            phase["gate"] = {"status": decision, "reviewer": reviewer.strip(), "note": note.strip(), "updated_at": utc_now()}
            if decision == "accepted":
                next_phase = next((item for item in project["phases"] if item["order"] == phase["order"] + 1), None)
                if next_phase and next_phase["status"] == "blocked":
                    next_phase["status"] = "ready"
            project["metrics"]["review_iterations"] += 1
            project["activity"].append(self._event("gate_decided", f"{phase['title']} was {decision} by {reviewer.strip()}."))
            self._touch(project)
            self._write(state)
            return copy.deepcopy(phase)

    def add_risk(self, project_id: str, payload: dict) -> dict:
        title = str(payload.get("title", "")).strip()
        if not title:
            raise ValueError("A risk title is required.")
        with self.lock:
            state = self._read()
            project = self._find(state, project_id)
            risk = {
                "id": new_id("risk"), "title": title, "owner": str(payload.get("owner", "unassigned")),
                "probability": str(payload.get("probability", "medium")), "impact": str(payload.get("impact", "medium")),
                "mitigation": str(payload.get("mitigation", "")), "status": "open", "updated_at": utc_now(),
            }
            project["risks"].append(risk)
            project["activity"].append(self._event("risk_added", f"Risk '{title}' registered."))
            self._touch(project)
            self._write(state)
            return copy.deepcopy(risk)

    @staticmethod
    def _event(kind: str, message: str) -> dict:
        return {"id": new_id("event"), "kind": kind, "message": message, "at": utc_now()}

    @staticmethod
    def _touch(project: dict) -> None:
        project["updated_at"] = utc_now()

    @staticmethod
    def _summary(project: dict) -> dict:
        return {"id": project["id"], "name": project["name"], "brief": project["brief"], "status": project["status"], "updated_at": project["updated_at"], "phase_counts": {status: sum(phase["status"] == status for phase in project["phases"]) for status in {phase["status"] for phase in project["phases"]}}}

    @staticmethod
    def _find(state: dict, project_id: str) -> dict:
        project = next((item for item in state["projects"] if item["id"] == project_id), None)
        if not project:
            raise ValueError("Project not found.")
        return project

    @staticmethod
    def _phase(project: dict, phase_id: str) -> dict:
        phase = next((item for item in project["phases"] if item["id"] == phase_id), None)
        if not phase:
            raise ValueError("Phase not found.")
        return phase

    @staticmethod
    def _agent(agent_id: str) -> dict:
        return next(agent for agent in AGENTS if agent["id"] == agent_id)

    @staticmethod
    def _blockers(project: dict, phase: dict) -> list[str]:
        if phase["order"] == 0:
            return []
        prior = next(item for item in project["phases"] if item["order"] == phase["order"] - 1)
        return [] if prior["status"] == "accepted" else [f"{prior['title']} must be accepted by its human completion gate."]

    @staticmethod
    def _record_brief(project: dict, brief: str, owner: str) -> None:
        project["knowledge"].append({"id": new_id("knowledge"), "title": "Product brief", "content": brief, "kind": "requirement", "status": "draft", "owner": owner, "version": 1, "confidence": 0.85, "links": [], "created_at": utc_now(), "updated_at": utc_now()})


STORE = AIOSStore(DATA_FILE)


class APIHandler(SimpleHTTPRequestHandler):
    """Static dashboard plus a small JSON API. No framework or database required."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(STATIC_DIR), **kwargs)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            return self._json({"status": "ok", "provider": STORE.provider.name, "time": utc_now()})
        if parsed.path == "/api/agents":
            return self._json({"agents": AGENTS})
        if parsed.path == "/api/projects":
            return self._json(STORE.snapshot())
        if parsed.path.startswith("/api/projects/") and parsed.path.endswith("/context"):
            project_id = parsed.path.split("/")[3]
            query = parse_qs(parsed.query).get("q", [""])[0]
            return self._handle(lambda: STORE.context(project_id, query or "project architecture"))
        if parsed.path.startswith("/api/projects/"):
            project_id = parsed.path.split("/")[3]
            return self._handle(lambda: STORE.project(project_id))
        return super().do_GET()

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        payload = self._body()
        if parsed.path == "/api/projects":
            return self._handle(lambda: STORE.create_project(payload.get("name", ""), payload.get("brief", "")), HTTPStatus.CREATED)
        parts = parsed.path.strip("/").split("/")
        if len(parts) >= 4 and parts[:2] == ["api", "projects"]:
            project_id = parts[2]
            action = "/".join(parts[3:])
            routes = {
                "brief": lambda: STORE.update_brief(project_id, payload.get("brief", "")),
                "knowledge": lambda: STORE.add_knowledge(project_id, payload),
                "risks": lambda: STORE.add_risk(project_id, payload),
                "phases/run": lambda: STORE.run_phase(project_id, payload.get("phase_id", "")),
                "phases/gate": lambda: STORE.gate_phase(project_id, payload.get("phase_id", ""), payload.get("decision", ""), payload.get("reviewer", ""), payload.get("note", "")),
            }
            if action in routes:
                return self._handle(routes[action])
        self._json({"error": "Unknown endpoint."}, HTTPStatus.NOT_FOUND)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except json.JSONDecodeError:
            self._json({"error": "Request body must be valid JSON."}, HTTPStatus.BAD_REQUEST)
            raise ValueError("Invalid JSON")

    def _handle(self, operation, status: HTTPStatus = HTTPStatus.OK) -> None:
        try:
            self._json(operation(), status)
        except ValueError as exc:
            self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except Exception as exc:  # pragma: no cover - defensive boundary for the HTTP process
            self._json({"error": f"Unexpected server error: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def _json(self, body: dict, status: HTTPStatus = HTTPStatus.OK) -> None:
        encoded = json.dumps(body, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, format: str, *args) -> None:
        print(f"[AI-OS] {self.address_string()} - {format % args}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the AI-OS local control plane.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    STORE.bootstrap()
    server = ThreadingHTTPServer((args.host, args.port), APIHandler)
    print(f"AI-OS is ready at http://{args.host}:{args.port} using {STORE.provider.name}.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nAI-OS stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
