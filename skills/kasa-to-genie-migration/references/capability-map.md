# Capability Map

Use this map to start classification, then verify the current installed Databricks skills,
official documentation, workspace feature availability, cloud/region support, limits, and
permissions before acting. When sources conflict, prefer current official documentation,
API schemas, and observed workspace behavior over an older installed skill, and record the
conflict and inspected versions.

Use the current cloud-specific versions of these official pages during live verification:

- [Legacy Databricks agents](https://docs.databricks.com/aws/en/agents/legacy)
- [Migrate a Knowledge Assistant to a Genie Agent](https://docs.databricks.com/aws/en/agents/agent-bricks/knowledge-assistant-migrate-to-genie-agents)
- [Analyze files in volumes with Genie Agents](https://docs.databricks.com/aws/en/genie-agents/volumes)
- [Connect tools and external sources to Genie Agents](https://docs.databricks.com/aws/en/genie-agents/external-tools)
- [Genie Agents API](https://docs.databricks.com/aws/en/genie-agents/conversation-api)

Status meanings:

- `direct`: normally representable by one replacement root or its supported topology
- `conditional`: requires a stated check or preparation step
- `external-retention`: not target behavior; preserve the artifact outside the target and
  verify it before legacy retirement
- `gap`: do not build the replacement root when the behavior is required

## Knowledge Assistant

| Legacy capability | Candidate Genie Agent representation | Default | Required checks |
|---|---|---:|---|
| Eligible saved KA configuration | Native KA migration or controlled rebuild | conditional | Prefer the supported native path when eligibility, placement, and generated configuration meet the migration contract; otherwise record why a rebuild is safer |
| Managed Unity Catalog volume | `data_sources.volumes` | direct | Managed volume, accessible path, supported files, current limits |
| Directory within a volume | Whole volume attachment | conditional | Entire volume is safe and relevant; Genie Agent cannot scope indexing to the directory |
| KA source description | Volume description | direct | Preserve source purpose and routing, not legacy boilerplate |
| KA global instructions | Structured source context plus at most one global text instruction | conditional | Resolve conflicts and keep source-specific rules out of global prose |
| KA examples and guidelines | Independent Agent-mode validation cases | direct | Do not copy into target context before parity testing |
| Per-answer citations | Agent-mode document citations | conditional | Verify citation availability and appropriateness on the target |
| Explicit file-source sync | Automatic Genie Agent re-indexing | direct | Validate indexing readiness; do not assume immediate freshness |
| Vector Search index source | No direct document-source mapping | gap | Requires separately approved movement to a managed volume or a verified current direct capability |
| UC table with file column | No direct document-source mapping | gap | Requires separately approved source redesign |
| KA serving endpoint | Genie Agent API or Genie Agent MCP contract | conditional | Caller request, auth, streaming, and response contracts must be migrated |
| KA permissions | New Agent and underlying-source grants | conditional | Permissions are not copied; test each persona |
| MLflow traces/history | Retained legacy or exported audit artifact | external-retention | Not copied into the target; verify retention, access, and policy before retirement |

## Supervisor Agent

An SA is not automatically equivalent to one Genie Agent root. Classify every tool, then
choose between preserving existing domain boundaries with Genie Agent sub-agents and
merging sources that genuinely belong to one coherent domain. Creating or modifying
dependent Agents requires separate scope and approval.

| SA tool or behavior | Candidate Genie Agent representation | Default | Required checks |
|---|---|---:|---|
| `genie_space` | Existing Genie Agent sub-agent, or merged structured sources when truly one domain | conditional | Prefer a sub-agent when independent ownership/context should remain; verify preview, Agent-mode caller compatibility, permissions, topology, and current limits before attaching |
| `knowledge_assistant` | Attach its eligible managed volumes | conditional | Apply every KA check above; do not retain endpoint coupling |
| `volume` | Volume source | direct | Managed volume, purpose description, permissions, limits |
| `uc_table`, `table`, `catalog`, or `schema` | Explicit tables or Metric Views | conditional | Narrow to intended governed sources; never attach an unbounded catalog by implication |
| `uc_function` | Supported Genie SQL function context or MCP tool | conditional | Semantics, input/output, permissions, and current Genie support are equivalent |
| `uc_connection` or `uc_mcp` | MCP service registered and governed through Unity Gateway | conditional | Current Genie Agent support, authentication, tool safety, and connection limit verified |
| Databricks-managed MCP connector | Genie Agent MCP connection | conditional | Connector availability, user OAuth, governance, and Agent-mode support verified |
| Web search | Current Genie Agent web-search capability | conditional | Cloud/region, compliance, data-handling, and product availability verified |
| `vector_search_index` | No direct source mapping for replacement document Q&A | gap | Do not hide the loss; require a supported current equivalent or source migration |
| `app` | No equivalent source/tool behavior | gap | Requires an architecture outside this skill |
| `serving_endpoint` or custom code agent | No equivalent source/tool behavior | gap | Requires Agent Bricks or another code-agent design, which is out of scope |
| `dashboard` or `lakeview_dashboard` | Underlying governed data sources, not dashboard behavior | conditional | Only valid when the requirement is data Q&A rather than dashboard invocation/rendering |
| Nested `supervisor_agent` | Supported Genie Agent sub-agent topology when each required child has an equivalent Agent | conditional | Do not recursively flatten; separately migrate any child that is not already an eligible Genie Agent, then verify nesting depth, run limits, cycles, permissions, and Agent-mode behavior |
| Routing instructions and tool descriptions | Source descriptions plus minimal global instruction | conditional | Revalidate all routing cases; do not simulate missing tools with prose |
| SA examples and guidelines | Independent validation cases | direct | Test expected source/tool behavior without teaching the target the exact answer |
| Managed endpoint and caller contract | Genie Agent API or MCP contract | conditional | Repoint every known caller under a separate gate |
| Stateful conversations | New Genie Agent conversations | conditional | Existing conversation IDs and histories do not migrate; verify client state handling |
| Streaming responses | Genie Agent streaming format | conditional | Update and test parsers; never assume event compatibility |
| OBO authentication | Genie Agent run-as-user plus per-user source/MCP permissions | conditional | Validate every materially different persona |

## Limit and availability checks

Do not hard-code the image's maturity labels into a live migration. Before design approval,
verify the current values and support for:

- maximum tables, Metric Views, volumes, MCP connections, and total serialized payload
- maximum sub-agents, nesting depth, per-question sub-agent runs, cycle rules, and whether
  every known caller supports Agent mode
- allowed volume types, file types, file sizes, page counts, and workspace volume count
- document indexing, Agent mode APIs, Lakebase, AI Functions, and required previews
- cloud, region, cross-Geo, and compliance restrictions
- supported MCP services and whether configuration is available to `Genie Code CLI`
  through the Databricks CLI or API, or needs a bounded UI handoff
- warehouse, Agent, Unity Catalog, volume, function, connection, and OAuth permissions

If a required check cannot run, use `conditional` or `gap`; never downgrade it to
`direct` based only on this document. Use `external-retention` only for non-behavioral
artifacts that can remain outside the replacement without reducing answer or tool parity.

## Mapping quality rules

- Preserve capabilities, not legacy object shapes.
- Preserve independent domain boundaries with sub-agents when flattening would lose
  ownership, instructions, permissions, or validation isolation.
- Prefer governed tables and Metric Views over copied calculations or instructions.
- Preserve source-specific routing in source descriptions.
- Keep global instructions short and genuinely global.
- Never expose unrelated files merely because the legacy KA used a volume directory.
- Never convert an unsupported tool into a textual promise that the Agent cannot fulfill.
- Never treat a successful creation call as behavioral parity.

