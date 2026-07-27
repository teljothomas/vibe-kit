# Session Reply Contract

The agent's reply after completing a phase MUST use exactly this form:

```
built: <deliverables>
gate:  <pass|fail + one line>
next:  <phase N+1 name>
```

## Fields

| Field | Format | Required |
|-------|--------|----------|
| `built` | Comma-separated list of files or deliverables produced | Yes |
| `gate` | `pass` or `fail — <one-line excerpt>` | Yes |
| `next` | `phase NN — <title>` of the next phase | Yes |

## Rules

1. The reply is at most **5 lines** total (the three fields above plus up to
   two blank separators).
2. Do **not** restate the phase contract, preview future work, or summarise
   what was done — the diff, the evidence file, and the commit trailers
   already capture it.
3. A `fail` gate **must** include the single most actionable line from the
   gate output (same excerpt the gate script prints).

## Machine parsing

P17's rework metric parses these replies. Each field is identified by its
label prefix (`built:`, `gate:`, `next:`) at the start of a line. Values
are trimmed of leading/trailing whitespace.
