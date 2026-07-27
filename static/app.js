const state = { projectId: null, project: null, provider: null };
const $ = (selector) => document.querySelector(selector);
const money = (value) => `$${Number(value || 0).toFixed(4)}`;

async function request(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "The request failed.");
  return data;
}

function toast(message, isError = false) {
  const node = $("#toast");
  node.textContent = message;
  node.className = isError ? "visible error" : "visible";
  window.setTimeout(() => { node.className = ""; }, 3200);
}

async function loadWorkspace() {
  const workspace = await request("/api/projects");
  state.provider = workspace.provider;
  $("#provider").textContent = `Provider: ${workspace.provider}`;
  renderProjects(workspace.projects);
  renderPlugins(workspace.plugins);
  if (!state.projectId && workspace.projects.length) await selectProject(workspace.projects[0].id);
}

function renderProjects(projects) {
  const list = $("#project-list");
  list.innerHTML = projects.map((project) => `
    <button class="project-item ${project.id === state.projectId ? "selected" : ""}" data-project="${project.id}">
      <strong>${escapeHtml(project.name)}</strong><span>${phaseProgress(project.phase_counts)} stages accepted</span>
    </button>`).join("") || "<p class=\"muted\">No projects yet.</p>";
  list.querySelectorAll("[data-project]").forEach((button) => button.addEventListener("click", () => selectProject(button.dataset.project)));
}

function phaseProgress(counts) { return counts.accepted || 0; }
function escapeHtml(value = "") { const d = document.createElement("div"); d.textContent = value; return d.innerHTML; }

function renderPlugins(plugins) {
  $("#plugins").innerHTML = plugins.length
    ? plugins.map((plugin) => `<div class="plugin"><strong>${escapeHtml(plugin.name)}</strong><span>${escapeHtml(plugin.version)}</span></div>`).join("")
    : "<p class=\"muted\">No local plugins discovered.</p>";
}

async function selectProject(id) {
  state.projectId = id;
  state.project = await request(`/api/projects/${id}`);
  $("#empty-state").hidden = true;
  $("#project-view").hidden = false;
  await loadWorkspace();
  renderProject();
}

function renderProject() {
  const project = state.project;
  $("#project-name").textContent = project.name;
  $("#project-brief").textContent = project.brief;
  const metrics = project.metrics;
  $("#metrics").innerHTML = [
    ["Accepted stages", `${project.phases.filter((phase) => phase.status === "accepted").length} / ${project.phases.length}`],
    ["Knowledge objects", project.knowledge.length],
    ["Agent tokens", metrics.actual_tokens.toLocaleString()],
    ["Tracked AI cost", money(metrics.actual_cost_usd)],
  ].map(([label, value]) => `<div class="metric"><span>${label}</span><strong>${value}</strong></div>`).join("");
  renderPhases(project.phases);
  renderKnowledge(project.knowledge);
  renderRisks(project.risks);
  renderActivity(project.activity);
}

function labelForAgent(id) { return id.split("_").map((word) => word[0].toUpperCase() + word.slice(1)).join(" "); }
function renderPhases(phases) {
  $("#phase-list").innerHTML = phases.map((phase) => {
    const actions = phase.status === "ready" || phase.status === "rejected"
      ? `<button class="primary compact" data-run="${phase.id}">Run agents</button>`
      : phase.status === "in_review"
        ? `<button class="secondary compact" data-evidence="${phase.id}">Evidence</button><button class="primary compact" data-gate="${phase.id}">Human gate</button>`
        : "";
    return `<article class="phase ${phase.status}">
      <div class="phase-order">${String(phase.order).padStart(2, "0")}</div>
      <div class="phase-copy"><h3>${escapeHtml(phase.title)}</h3><p>${escapeHtml(phase.deliverable)}</p><div class="agent-chips">${phase.agent_ids.map((id) => `<span>${labelForAgent(id)}</span>`).join("")}</div></div>
      <div class="phase-status"><span class="status ${phase.status}">${phase.status.replace("_", " ")}</span>${phase.gate.reviewer ? `<small>${escapeHtml(phase.gate.reviewer)}</small>` : ""}</div>
      <div class="phase-actions">${actions}</div>
    </article>`;
  }).join("");
  $("#phase-list").querySelectorAll("[data-run]").forEach((button) => button.addEventListener("click", () => runPhase(button.dataset.run)));
  $("#phase-list").querySelectorAll("[data-evidence]").forEach((button) => showEvidence(button.dataset.evidence));
  $("#phase-list").querySelectorAll("[data-gate]").forEach((button) => openGate(button.dataset.gate));
}

function renderKnowledge(items) {
  $("#context-results").innerHTML = items.slice(0, 7).map((item) => `<article class="knowledge"><div><span class="tag">${escapeHtml(item.kind)}</span><h3>${escapeHtml(item.title)}</h3><p>${escapeHtml(item.content)}</p></div><small>v${item.version} · ${(item.confidence * 100).toFixed(0)}%</small></article>`).join("") || "<p class=\"muted\">No knowledge recorded.</p>";
}

function renderRisks(risks) {
  $("#risk-count").textContent = risks.length;
  $("#risk-list").innerHTML = risks.length ? risks.map((risk) => `<article class="risk"><div><h3>${escapeHtml(risk.title)}</h3><p>${escapeHtml(risk.mitigation || "No mitigation recorded yet.")}</p></div><div><span class="risk-level ${risk.impact}">${escapeHtml(risk.impact)} impact</span><small>${escapeHtml(risk.owner)}</small></div></article>`).join("") : "<p class=\"muted\">No risks registered. Explicitly recording uncertainty is a strength.</p>";
}

function renderActivity(events) {
  $("#activity-list").innerHTML = events.slice().reverse().slice(0, 8).map((event) => `<li><span></span><div>${escapeHtml(event.message)}<small>${new Date(event.at).toLocaleString()}</small></div></li>`).join("") || "<li class=\"muted\">No activity yet.</li>";
}

async function runPhase(phaseId) {
  try {
    const result = await request(`/api/projects/${state.projectId}/phases/run`, { method: "POST", body: JSON.stringify({ phase_id: phaseId }) });
    if (result.status === "blocked") return toast(result.blockers[0], true);
    state.project = await request(`/api/projects/${state.projectId}`);
    renderProject();
    $("#run-title").textContent = result.phase.title;
    $("#run-artifact").textContent = result.run.artifact;
    $("#run-dialog").showModal();
    toast("Agent evidence is ready for review.");
  } catch (error) { toast(error.message, true); }
}

function showEvidence(phaseId) {
  const run = state.project.runs.filter((item) => item.phase_id === phaseId).at(-1);
  if (!run) return toast("No evidence has been captured for this phase.", true);
  $("#run-title").textContent = state.project.phases.find((phase) => phase.id === phaseId).title;
  $("#run-artifact").textContent = run.artifact;
  $("#run-dialog").showModal();
}

function openGate(phaseId) {
  const phase = state.project.phases.find((item) => item.id === phaseId);
  $("#gate-title").textContent = `Review: ${phase.title}`;
  $("#gate-form [name=phase_id]").value = phaseId;
  $("#gate-dialog").showModal();
}

async function buildContext() {
  const query = $("#context-query").value.trim() || "project architecture";
  try {
    const context = await request(`/api/projects/${state.projectId}/context?q=${encodeURIComponent(query)}`);
    renderKnowledge(context.items);
    toast(`Context built from ${context.items.length} traceable knowledge objects.`);
  } catch (error) { toast(error.message, true); }
}

function openDialog(id) { $(id).showModal(); }
function formData(form) { return Object.fromEntries(new FormData(form).entries()); }

$("#new-project-button").addEventListener("click", () => openDialog("#project-dialog"));
$("#small-new-project").addEventListener("click", () => openDialog("#project-dialog"));
$("#edit-brief").addEventListener("click", () => { $("#brief-form [name=brief]").value = state.project.brief; openDialog("#brief-dialog"); });
$("#add-knowledge").addEventListener("click", () => openDialog("#knowledge-dialog"));
$("#add-risk").addEventListener("click", () => openDialog("#risk-dialog"));
$("#run-context").addEventListener("click", buildContext);
$("#context-query").addEventListener("keydown", (event) => { if (event.key === "Enter") buildContext(); });

$("#project-form").addEventListener("submit", async (event) => { event.preventDefault(); try { const project = await request("/api/projects", { method: "POST", body: JSON.stringify(formData(event.target)) }); event.target.reset(); $("#project-dialog").close(); await selectProject(project.id); toast("Governed project created."); } catch (error) { toast(error.message, true); } });
$("#brief-form").addEventListener("submit", async (event) => { event.preventDefault(); try { state.project = await request(`/api/projects/${state.projectId}/brief`, { method: "POST", body: JSON.stringify(formData(event.target)) }); $("#brief-dialog").close(); renderProject(); toast("Brief saved as versioned knowledge."); } catch (error) { toast(error.message, true); } });
$("#knowledge-form").addEventListener("submit", async (event) => { event.preventDefault(); try { await request(`/api/projects/${state.projectId}/knowledge`, { method: "POST", body: JSON.stringify(formData(event.target)) }); event.target.reset(); $("#knowledge-dialog").close(); state.project = await request(`/api/projects/${state.projectId}`); renderProject(); toast("Knowledge object added."); } catch (error) { toast(error.message, true); } });
$("#risk-form").addEventListener("submit", async (event) => { event.preventDefault(); try { await request(`/api/projects/${state.projectId}/risks`, { method: "POST", body: JSON.stringify(formData(event.target)) }); event.target.reset(); $("#risk-dialog").close(); state.project = await request(`/api/projects/${state.projectId}`); renderProject(); toast("Risk registered."); } catch (error) { toast(error.message, true); } });
$("#gate-form").addEventListener("submit", async (event) => { event.preventDefault(); try { await request(`/api/projects/${state.projectId}/phases/gate`, { method: "POST", body: JSON.stringify(formData(event.target)) }); $("#gate-dialog").close(); state.project = await request(`/api/projects/${state.projectId}`); renderProject(); toast("Human gate decision recorded."); } catch (error) { toast(error.message, true); } });

loadWorkspace().catch((error) => toast(error.message, true));
