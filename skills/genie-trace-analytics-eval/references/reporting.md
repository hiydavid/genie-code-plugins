# Trace Analytics and Evaluation Card

Return this card directly in Genie Code CLI or Workspace Genie Code. In headless Genie
Code CLI runs, emit only the requested JSON/schema output.

```markdown
# Genie Trace Analytics and Evaluation

**Scope:** `<table(s)>`, `<start UTC>` to `<end UTC>`, `<product/cohort>`
**Coverage:** `<turns> turns`, `<conversations> conversations`, `<active users or hidden>`
**Telemetry warnings:** `<delivery, permission, truncation, backfill, or None observed>`

## Operations
| Metric | Result |
| --- | ---: |
| Error turns | `<count / rate>` |
| p50 / p95 duration | `<ms / ms>` |
| Positive / negative feedback | `<count / count>` |
| Incomplete payloads | `<count>` |

## Evaluation
| Criterion | Evaluated | Positive / Mean | Missing | Errors |
| --- | ---: | ---: | ---: | ---: |
| `<criterion>` | `<n>` | `<rate or mean>` | `<n>` | `<n>` |

## Priority Findings
- `<failure cluster with bounded evidence and source trace IDs>`

## Limits and Next Action
- `<coverage caveat, unsupported scorer, or handoff>`
```

Do not show requester identifiers, raw prompts/responses, comments, or tool payloads in
the card. Link to approved MLflow runs or trace IDs instead. A scorecard is incomplete if
it hides missing sessions or scorer errors inside the pass-rate denominator.

