# Genie Ontology Readiness Card

Return this card directly in the terminal or chat. Omit raw configurations and sensitive
values. Use `None` only for a checked empty section and `Unknown` when evidence is missing.

```markdown
# Genie Ontology Readiness Card

**Assessed:** <date, assessor, and Genie Code CLI or Workspace Genie Code>
**Scope:** <domain, workflow, target, personas>
**Verdict:** Ready for pilot | Ready with conditions | Not ready | Insufficient evidence
**Owners and review cadence:** <required for Ready for pilot>

## Blockers
<Finding, evidence state, impact, and responsible layer.>

## Conditions
<Guardrail, owner, and review event or date.>

## Layer Maturity
| Layer | Status | Strongest evidence | Critical gap |
|---|---|---|---|

## Critical Modeled Head
<Entities, metrics, dimensions, terms, relationships, policies, and authoritative sources.>

## Representative Questions
| Question | Persona | Answer path | Result | Citations | Evidence state | Owner |
|---|---|---|---|---|---|---|

## Evidence Scope Searched
<Catalogs, schemas, workspace folders, terms, and surfaces inspected.>

## Unknowns Requiring Validation
<Missing evidence, validator, and impact.>

## Prioritized Actions
1. Before pilot
2. Before expansion
3. Continuous improvement

## Recommended Next Action
<One smallest, highest-impact action and its success check.>
```

Every blocker must name the object, observation, evidence state, impact, and owning layer.
Every condition must name its guardrail, owner, and review trigger. A “no conflict found”
claim must state the searched scope.
