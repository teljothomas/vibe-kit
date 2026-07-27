# Vibe-Kit — Usage Plan

Operations manual. For the protocol's reasoning, see `vibe-bootstrap-kit.md`; for the
adoption case, `README.md`. This file is only: what to run, in what order.

---

## 0. Component map — what each piece actually does

| File / folder | What it is | When it fires |
|---|---|---|
| `plugins/vibe-kit/skills/vibe-init/SKILL.md` | The prerequisite interview + scaffolder | Model-invoked when you ask to build something in a repo with no `docs/state.json` |
| `plugins/vibe-kit/skills/next/SKILL.md` | Runs one phase | You type `/vibe-kit:next` |
| `plugins/vibe-kit/agents/explorer.md` | Quarantined reader (haiku, read-only) | Guard blocks a read, or a gate failure needs digging into |
| `plugins/vibe-kit/hooks/hooks.json` | Wires the guard + post-write gate | Every session, automatically |
| `plugins/vibe-kit/scripts/guard.py` | Blocks reads outside the phase's `Read:` line | Every Bash/Read/Grep/Glob call |
| `plugins/vibe-kit/templates/*` | Copied INTO each new project by vibe-init | Once, at scaffold time |
| `templates/gate.py` | Reference only — never runs as-is | Rewrite in the project's own language |

You install the **plugin** once. Vibe-init copies the **templates** fresh into every project it scaffolds.

---

## 1. One-time install (Claude Code)

```bash
cd vibe-kit
git init && git add . && git commit -m "vibe-kit v1"
git remote add origin <your-private-repo-url>
git push -u origin main
```

```bash
/plugin marketplace add <you>/vibe-kit
/plugin install vibe-kit@vibe-kit-marketplace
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

---

## 4. Retrofitting an in-flight project — Repurpose specifically

**Do not migrate Repurpose's existing STATE.md system mid-build.** It's already a working
spec-first workflow at phase 12+ of 33; ripping out STATE.md for `state.json` now is exactly
the kind of contract churn §7 of the bootstrap kit warns against, for a build that's already
disciplined. Migrating the tool that fixes the problem shouldn't itself become the problem.

Instead, take the two upgrades that don't require a rewrite:

- **Archive STATE.md now** (original recommendation, still correct) — drop it to the compact
  table form and move phase-by-phase notes to `STATE_ARCHIVE.md`. Reversible, low-risk, most
  of the token win.
- **Adopt the guard, not the scaffold.** Hand-write a minimal `docs/state.json` that just
  mirrors Repurpose's current phase number (`{"phase": "12b", ...}`), point one phase file at
  Repurpose's existing PIPELINES/CONTRACTS docs via its `Read:` line, and the hook enforces
  read-scope on your existing structure without you re-deriving 33 phase files.

Full migration to `state.json`-as-source-of-truth is worth it starting your **next** project,
where there's no sunk cost in the STATE.md format.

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
  expanding writes a `-amend.md` and the gate blocks until you approve it.

---

## 6. When something breaks

| Symptom | Cause | Fix |
|---|---|---|
| "malformed YAML frontmatter" on a skill | A frontmatter value isn't valid YAML — usually a comma-separated list of quoted strings without `[...]` brackets, or curly “smart quotes” from copy-pasting instead of downloading the file | Re-download the file rather than retyping/copy-pasting it; if hand-editing, keep quotes straight (`"`) not curly (`"` `"`) |
| Guard blocks a read that should be fine | File genuinely isn't on the phase's `Read:` line | Amend the `Read:` line (narrowing-class edit, no approval needed) rather than fighting the guard |
| Gate won't pass, no code changed | A `docs/phases/phase-NN-amend.md` is sitting unapproved | Review and merge it, or delete it to reject |
| Plugin not triggering on "build me X" | Description-matching missed, or you're not in an empty-scaffold repo | Invoke directly: `/vibe-kit:vibe-init` |
| Go/Rust project pulled in Python | Something copied `templates/gate.py` verbatim instead of rewriting it | Rewrite the gate in the project's own language; keep the `--phase`/`--quick`/exit-code/one-line-output contract |

---

## 7. Continuing this build in a Claude Code session

Claude Code has no import path for a claude.ai chat — its session memory and this chat's
memory are separate, unsynced systems (confirmed current as of this writing; Claude Code
keeps its own per-project memory on disk, not the same store as claude.ai). There's no
button that moves this conversation over. What actually works:

1. Unzip `vibe-kit.zip` into wherever your projects live, `cd` into it, run `claude`.
2. First message, paste the block below — it's everything Claude Code needs and nothing
   it doesn't:

```
Context: this is the vibe-kit plugin repo — a spec-first build protocol (see
vibe-bootstrap-kit.md and README.md if present). It's already built and tested: guard.py
verified against 12 hook payloads (blocks out-of-scope reads/find/grep, exempts subagents,
no-ops outside a vibe-kit repo), gate.py template verified for amendment-blocking and
fail-closed behavior. One open item: the subagent-exemption key in hook payloads varies by
Claude Code version — verify with --debug before trusting it, per INSTALL.md.

Task: <what you actually want done this session>
```

3. From here on, Claude Code's own `--continue` / `--resume` (or `/resume` inside a session)
   picks this session back up — that part *is* native, just local to this machine and this
   directory from now on.

If you want the interview to run inside this handoff too, just say "build me X" after
pasting the block above — `vibe-init` fires the same way it would from a cold start.
