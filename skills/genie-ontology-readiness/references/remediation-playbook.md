# Remediation Playbook

Read this only after completing the readiness card and when the user wants to address a
finding. Remove one material gap and verify it; do not turn the assessment into a broad
cleanup.

## Choose one action

Prioritize safety and permissions, then physical data integrity, conflicting semantics,
failed evaluation or missing evidence, expansion constraints, and continuous improvement.
Within a priority, harden the critical modeled head before enriching long-tail context.
Fix meaning at its authoritative layer rather than compensating with general instructions.

| Finding | Owning surface | Route |
|---|---|---|
| Grain, identity, freshness, or source logic | Pipeline or data model | `databricks-pipelines` or `databricks-jobs` |
| Metadata, tags, certification, grants, or fine-grained controls | Unity Catalog | `databricks-unity-catalog` |
| Measures, dimensions, filters, joins, or reusable KPI logic | Metric View | `databricks-metric-views` |
| Cross-asset business concept or synonym | Unity Catalog Page | [ontology-apis.md](ontology-apis.md), `Workspace Genie Code`, or Discover |
| One table's purpose, use, sources, or caveats | Table metadata or Wiki | `databricks-unity-catalog`, `Workspace Genie Code`, or Catalog Explorer |
| Stale Agent context, scope, or benchmark | Genie Agent | `databricks-genie-agents` |
| Genie One answer or citation behavior | Genie One evaluation | `databricks-data-discovery`, Genie One MCP, or Genie One UI |

## Approval and execution

Before mutation, show the finding and evidence, exact target objects, owning layer,
proposed change, expected improvement, non-goals, required privileges, side effects,
affected users, verification, and recovery when relevant. Wait for explicit in-chat
approval naming the action and targets. Assessment approval or host tool approval does
not authorize mutation, and one action does not authorize later fixes.

After approval:

1. Use the owning skill or native workspace surface and preserve the `SKILL.md` runtime,
   profile, and safety contract.
2. Show the observed result or structural diff when the surface supports review.
3. Re-run the affected checks and representative questions before broader regression tests.
4. Update evidence states, layer statuses, conditions, and the overall verdict.
5. Stop after the approved action and offer any next action separately.

Stop without further mutation when permissions are insufficient, validation fails, the
change reaches outside the declared scope, or the user declines it.

## Surface-specific safeguards

- **Metric Views:** Use one governed definition for reusable KPIs. Add reviewed comments,
  display names, synonyms, and formats where useful. Validate generated SQL and results.
- **Pages:** Use for authoritative concepts spanning assets. Confirm owner, Sources,
  Related assets, and Domain. In `Genie Code CLI`, follow
  [ontology-apis.md](ontology-apis.md) for API-backed drafts, updates, links, and read-back.
  Draft and publication are separate review points because publication changes visibility.
- **Domains:** Use the Domains API for hierarchy and resource metadata, but governed tags
  for asset assignment. Treat Domain changes, tag assignment, and inherited impact as
  separate approvals. Never default to forced deletion.
- **Wikis:** Use for one table's context. Wikis remain Beta, inherit table-metadata
  visibility, and do not support customer-managed-key encryption. Keep sensitive content
  out and reconcile the Wiki with independent table comments.
- **Domains and tags:** Assignment follows governed-tag permissions. Never place sensitive
  content in names, values, descriptions, or other tag metadata.
- **Certification:** Certify only under the organization's approval standard. Confirm
  downstream impact before deprecating an asset.
- **Governance:** Prefer group-based grants and ABAC policies when they simplify consistent
  protection. Never broaden access merely to make an evaluation pass.
- **Evaluation:** Verify facts, SQL, citations, answer path, and persona behavior. Correct
  the source that owns the failure instead of masking it with unrelated prose.
