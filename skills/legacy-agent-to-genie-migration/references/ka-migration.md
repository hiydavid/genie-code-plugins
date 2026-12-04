# Knowledge Assistant Migration

Read this guide when the primary legacy resource is a Knowledge Assistant (KA). When a
Supervisor Agent contains a linked KA, read only the source inspection and capability
mapping needed to classify that dependency; do not migrate the KA under the Supervisor
Agent root-creation approval.

Verify current behavior against the cloud-specific versions of these official pages:

- [Legacy Databricks agents](https://docs.databricks.com/aws/en/agents/legacy)
- [Migrate a Knowledge Assistant to a Genie Agent](https://docs.databricks.com/aws/en/agents/agent-bricks/knowledge-assistant-migrate-to-genie-agents)
- [Analyze files in volumes with Genie Agents](https://docs.databricks.com/aws/en/genie-agents/volumes)
- [Genie Agents API](https://docs.databricks.com/aws/en/genie-agents/conversation-api)

Official documentation, live API schemas, workspace feature availability, and observed
behavior take precedence over this starting map. Record inspected versions and unresolved
conflicts as unknowns.

## Read-only inspection

Inspect every knowledge source and distinguish:

- managed Unity Catalog volume or volume directory
- Vector Search index
- Unity Catalog table with a file column
- unavailable, empty, or inaccessible source

Capture source purpose, routing description, examples, citation expectations, sync state,
permissions, endpoint contract, and source eligibility without retrieving document bodies.
Include every saved behavior in the stable configuration projection defined by
[migration-protocol.md](migration-protocol.md).

## Strategy selection

Choose exactly one strategy:

- **Native KA migration:** Prefer the supported native path when current eligibility,
  target placement, generated configuration, and documented omissions meet the migration
  contract. Check what it migrates, omits, chooses automatically, and does to the legacy
  editing state. Especially prefer this path in `Workspace Genie Code` when it satisfies
  the contract.
- **KA controlled rebuild:** Use only when target placement, deterministic configuration
  control, unsupported sources, or another recorded requirement makes it safer than the
  native path. State the specific reason for bypassing native migration.

Map eligible managed volumes to `data_sources.volumes`. Turn source-specific purpose and
routing into volume descriptions. Synthesize at most one short global instruction for
behavior that cannot be represented in structured source context. Preserve name and
description when useful, but make the target identity unambiguous. Do not copy legacy
examples into target context by default.

When a KA source points to a directory, Genie Agent indexing covers the entire volume.
Verify that unrelated or sensitive documents would not enter scope. Otherwise block and
propose separately approved preparation of a dedicated managed volume.

## Capability mapping

| Legacy capability | Candidate Genie Agent representation | Default | Required checks |
|---|---|---:|---|
| Eligible saved KA configuration | Native KA migration or KA controlled rebuild | conditional | Prefer native migration when eligibility, placement, and generated configuration meet the migration contract; otherwise record why a rebuild is safer |
| Managed Unity Catalog volume | `data_sources.volumes` | direct | Managed volume, accessible path, supported files, current limits |
| Directory within a volume | Whole volume attachment | conditional | Entire volume is safe and relevant; Genie Agent cannot scope indexing to the directory |
| KA source description | Volume description | direct | Preserve source purpose and routing, not legacy boilerplate |
| KA global instructions | Structured source context plus at most one global text instruction | conditional | Resolve conflicts and keep source-specific rules out of global prose |
| KA examples and guidelines | Independent Agent-mode validation cases | direct | Do not copy into target context before parity testing |
| Per-answer citations | Agent-mode document citations | conditional | Verify citation availability and appropriateness on the target |
| Explicit file-source sync | Automatic Genie Agent re-indexing | direct | Validate indexing readiness; do not assume immediate freshness |
| Vector Search index source | No direct document-source mapping | gap | Requires separately approved movement to a managed volume or a verified current direct capability |
| UC table with file column | No direct document-source mapping | gap | Requires separately approved source redesign |
| KA serving endpoint | Genie Agent API or Genie Agent MCP contract | conditional | Caller request, authentication, streaming, and response contracts must be migrated |
| KA permissions | New Agent and underlying-source grants | conditional | Permissions are not copied; test each persona |
| MLflow traces or history | Retained legacy or exported audit artifact | external-retention | Not copied into the target; verify retention, access, and policy before retirement |

## Build approval and verification

For native migration, add these items to Gate B:

- stable legacy revision or configuration hash
- documented migration omissions and automatically chosen fields
- expected effect on legacy editing state
- expected post-migration configuration and read-back verification

Immediately before native migration, re-check eligibility and the stable legacy revision or
hash. After migration, read back the top-level metadata and full parsed configuration,
hash the observed complete envelope, and compare every expected migrated behavior and
documented omission. A mismatch or unavailable read-back blocks cutover and does not
authorize a corrective edit.

For a KA controlled rebuild, use the shared complete-envelope approval and verification in
the migration protocol. Source redesign or document copying remains a separate Gate A
mutation and is not implied by either build strategy.

## Validation and availability checks

- Use Agent mode for document questions and verify expected facts, authoritative sources,
  citations, and answer quality across every material permission persona.
- Wait for indexing by following `databricks-genie-agents`; one successful document probe
  does not prove that every file is indexed.
- Verify current limits for volumes, allowed volume types, file types, file sizes, page
  counts, total serialized payload, and workspace volume count.
- Verify document indexing, Agent-mode APIs, cloud, region, cross-Geo, compliance,
  warehouse, Agent, and volume permissions.
- Never treat successful target creation or one fluent document answer as behavioral
  parity.
