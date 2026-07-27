---
name: next
description: Start the next build phase in a vibe-kit repo. Loads state.json and the current phase spec, then builds and gates it.
---

# Next phase

State: !`cat docs/state.json 2>/dev/null || echo '{"error":"no docs/state.json — run /vibe-kit:vibe-init first"}'`

Phase context: ```!
PHASE=$(python3 -c "import json;print(json.load(open('docs/state.json'))['phase'])" 2>/dev/null)
if vibe context --phase $PHASE 2>/dev/null; then
  echo "(Context loaded from pack)"
else
  cat docs/phases/phase-$PHASE.md 2>/dev/null || echo "(no phase file)"
fi
```

Pending amendment: !`ls docs/phases/*-amend.md 2>/dev/null || echo none`

## Do

1. If an amendment file is pending, stop. Show diff and ask for approval.
2. Read only the files on the `Read:` line. They are the only ones permitted.
3. Write the phase's deliverables. Final code, once. No stubs, no full-file rewrites.
4. Run the `Gate:` command. Read the exit code and at most one failure line.
5. On pass, the gate appends the log entry to `docs/state.json`. Commit with a one-line message.
6. Reply in this form, nothing more:

```
built: <deliverables>
gate:  <pass|fail + one line>
next:  <phase N+1 name>
```

Then tell the user to `/clear` before the next phase.

Anything outside the `Read:` line goes to `vibe-kit:explorer` subagent.
