---
name: approve
description: Reports pending approvals and tells the human what to run. Must never invoke `vibe approve`.
when_to_use: user asks to approve a phase, review a phase, or check if approval is needed
allowed-tools: Read Bash(vibe status)
---

# Approve Phase

This skill is strictly READ-ONLY. Human gates require human execution.
Never invoke `vibe approve` on behalf of the user.

Status check: !`vibe status`

## Do

1. Read the `vibe status` output.
2. If `pending approval:` shows a phase, tell the user exactly what command to copy-paste:
   - Standard: `vibe approve NN`
   - Signed: `vibe approve NN --sign` (if the repo uses signed governance)
3. If no phase is pending, tell them nothing needs approval right now.
4. If they ask you to do it for them, refuse and explain that `vibe approve` is an interactive, human-only command by design.
