# Vibe-Kit — Usage Plan

Operations manual. For the protocol's reasoning, see `vibe-bootstrap-kit.md`; for the
adoption case, `README.md`. This file is only: what to run, in what order.

---

## 0. Component map — what each piece actually does

| File / folder | What it is | When it fires |
|---|---|---|
| `plugins/vibe-kit/skills/vibe-init/SKILL.md` | The prerequisite interview + scaffolder | Model-invoked when you ask to build something in a repo with no `docs/state.json` |
| `plugins/vibe-kit/skills/next/SKILL.md` | Runs one phase | You type `/vibe-kit:next` |
| `plugins/vibe-kit/skills/approve/SKILL.md` | Reports pending approvals and tells the human what to run | You ask to approve/review a phase — never runs `vibe approve` itself |
| `plugins/vibe-kit/agents/explorer.md` | Quarantined reader (haiku, read-only) | Guard blocks a read, or a gate failure needs digging into |
| `plugins/vibe-kit/hooks/hooks.json` | Wires the guard + post-write gate | Every session, automatically |
| `plugins/vibe-kit/scripts/guard.py` | Blocks reads outside the phase's `Read:` line | Every Bash/Read/Grep/Glob call |
| `plugins/vibe-kit/templates/*` | Copied INTO each new project by vibe-init | Once, at scaffold time |
| `plugins/vibe-kit/templates/packs/{nextjs-app,fastapi-service,cli-tool}/` | Pre-filled `policy.yaml` + native `gate` + starter phase set per stack | Copied in manually on top of a fresh scaffold — see `INSTALL.md` |
| `templates/gate.py` | Reference only — never runs as-is | Rewrite in the project's own language |
| `.github/workflows/vibe.yml` | CI backstop: `vibe verify` + `scripts/gate` on every PR | The one tier `--no-verify` can't skip |

You install the **plugin** once. Vibe-init copies the **templates** fresh into every project it scaffolds.

---

## 1. One-time install (Claude Code)

```bash
/plugin marketplace add teljothomas/vibe-kit
/plugin install vibe-kit@vibe-kit-marketplace
```

To run a private fork instead, push this repo somewhere you control and point the
marketplace at that owner — the two commands are otherwise identical:

```bash
gh repo create <your-org>/vibe-kit --private --source=. --push
# then, in Claude Code:
/plugin marketplace add <your-org>/vibe-kit
```

Add the 3-line backstop to `~/.claude/CLAUDE.md` (covers the rare case where skill
description-matching misses the trigger):

```
If this repo has no docs/state.json, do NOT write code and do NOT explore the repo.
Invoke the vibe-kit:vibe-init skill instead.
If docs/state.json exists, follow AGENTS.md and read only the current phase's Read: line.
```

Verify:
```bash
claude plugin validate ./plugins/vibe-kit --strict
claude plugin details vibe-kit
python -m vibe doctor --strict
```

`--debug` once to confirm the guard sees subagent dispatches correctly (see `INSTALL.md`
— the exemption key name varies by Claude Code version).

---

## 2. Install shims for Cursor / Antigravity

Vibe-init does this automatically during scaffold (§3 below), per-project. If you want it
available without running the interview first:

- **Cursor** — paste THE RULE (bootstrap kit §0) into Settings → Rules (global, User Rules).
- **Antigravity** — `/learn` THE RULE once; it persists as a workspace rule.

Both tools still rely on `AGENTS.md` for the session protocol — vibe-init writes it into
every scaffolded project regardless of which tool you're in.

---

## 3. Starting a brand-new project

```
you: build me <whatever>
```

That's the whole invocation — description-matching on `vibe-init` should fire on its own.
Then:

1. Answer the 6 questions in one message. `auto` is valid for everything except Q1.
2. Approve the phase list before it writes phase files. This is your only gate on scope
   before real work starts — read it.
3. Wait for: `Scaffold ready. /clear, then say "next" to start Phase 00.`
4. `/clear`.
5. `/vibe-kit:next` (or just `next`).

Repeat step 5, with `/clear` between each phase, until done.

If the stack matches one of the starter packs (`nextjs-app`, `fastapi-service`, `cli-tool`),
copy that pack's `policy.yaml`, `gate`, and `phases/*.md` on top of the scaffold before
Phase 00 — see `INSTALL.md`'s "Starter packs" section. It saves writing a first phase set
and a `token_budget`/`models`/`module_roots` policy from scratch; everything past Phase 00
is still yours to write.

---

## 4. Retrofitting an in-flight project

**Do not migrate an existing session-notes system (e.g. a hand-maintained `STATE.md`)
mid-build.** If a project already has a working spec-first workflow partway through its own
phase count, ripping out its state tracking for `docs/state.json` now is exactly the kind of
contract churn §7 of the bootstrap kit warns against, for a build that's already disciplined.
Migrating the tool that fixes the problem shouldn't itself become the problem.

Instead, take the two upgrades that don't require a rewrite:

- **Archive the old notes file now.** Drop it to a compact table form and move
  phase-by-phase notes to an archive file. Reversible, low-risk, most of the token win.
- **Adopt the guard, not the scaffold.** Hand-write a minimal `docs/state.json` that just
  mirrors the project's current phase number (`{"phase": "12b", ...}`), point one phase file
  at the project's existing design docs via its `Read:` line, and the hook enforces
  read-scope on the existing structure without re-deriving every phase file from scratch.

Full migration to `state.json`-as-source-of-truth is worth it starting your **next** project,
where there's no sunk cost in the old format.

---

## 5. Daily loop, once scaffolded

```
next  →  built / gate / next  →  /clear  →  next  →  ...
```

- A gate **FAIL** — read the one line, fix, re-run `next`. Don't paste full logs back;
  if you need to see more, that's what the explorer subagent is for.
- Need a file outside the phase's `Read:` line — don't fight the guard. Say so; the model
  dispatches `explorer`, gets ≤10 lines back, keeps going.
- Scope changed mid-phase — narrowing edits the phase file directly (no approval);
  expanding, or touching `docs/contracts/`, writes a `-amend.md` and the gate blocks until
  you approve it.

---

## 6. When something breaks

| Symptom | Cause | Fix |
|---|---|---|
| "malformed YAML frontmatter" on a skill | A frontmatter value isn't valid YAML — usually a comma-separated list of quoted strings without `[...]` brackets, or curly “smart quotes” from copy-pasting instead of downloading the file | Re-download the file rather than retyping/copy-pasting it; if hand-editing, keep quotes straight (`"`) not curly (`"` `"`) |
| Guard blocks a read that should be fine | File genuinely isn't on the phase's `Read:` line | Amend the `Read:` line (narrowing-class edit, no approval needed) rather than fighting the guard |
| Gate won't pass, no code changed | A `docs/phases/phase-NN-amend.md` is sitting unapproved | Review and merge it, or delete it to reject |
| Plugin not triggering on "build me X" | Description-matching missed, or you're not in an empty-scaffold repo | Invoke directly: `/vibe-kit:vibe-init` |
| Go/Rust project pulled in Python | Something copied `templates/gate.py` verbatim instead of rewriting it | Rewrite the gate in the project's own language; keep the `--phase`/`--quick`/exit-code/one-line-output contract |
| A pack's `policy.yaml` fails to parse | A key outside the accepted subset (`vibe/policy.py`'s `_ALL_KEYS`) was added by hand | Only `require_human`, `banned_deps`, `module_roots`, `max_files_changed`, `max_insertions`, `token_budget`, `models` are accepted — extend the parser, don't invent a key it doesn't know |
| `vibe doctor --strict` fails but `vibe doctor` passes | An install-completeness WARN (hooks not installed, a resident file over budget) — this is the release check, it doesn't tolerate those | Run `vibe hooks install`, or trim the offending `AGENTS.md`/`CLAUDE.md`/`SKILL.md` |
| CI is green locally but red on the PR | `.github/workflows/vibe.yml` gates whatever phase `docs/state.json` says is current on that commit, not the one you're actively working on locally | Make sure the phase you gated locally is the one you pushed |

---

## 7. Continuing vibe-kit's own development

This repo is itself a vibe-kit project — `AGENTS.md` and `docs/phases/phase-NN.md` are the
session protocol and the phase contracts, same as any project this tool scaffolds. To pick
the build back up in a new session: run `vibe status`, read the phase file it points at, and
follow `AGENTS.md` from there. There's no separate handoff document to maintain — that's the
whole point of `docs/state.json` being the source of truth instead of prose notes.
