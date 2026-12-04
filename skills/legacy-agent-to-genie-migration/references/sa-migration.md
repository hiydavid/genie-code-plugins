# Supervisor Agent Migration

Read this guide when the primary legacy resource is a Supervisor Agent (SA). An SA is not
automatically equivalent to one Genie Agent root. This mode performs an **SA topology
rebuild**, not native KA migration: classify every tool, preserve independent domain
boundaries when needed, and stop when one supported replacement topology cannot represent
required behavior.

Verify current behavior against the cloud-specific versions of these official pages:

- [Legacy Databricks agents](https://docs.databricks.com/aws/en/agents/legacy)
- [Connect tools and external sources to Genie Agents](https://docs.databricks.com/aws/en/genie-agents/external-tools)
- [Genie Agents API](https://docs.databricks.com/aws/en/genie-agents/conversation-api)

Official documentation, live API schemas, workspace feature availability, and observed
behavior take precedence over this starting map. Record inspected versions and unresolved
conflicts as unknowns.

## Read-only inspection

Inspect every tool recursively enough to classify it without mutating dependencies or
querying sensitive content. Capture tool type, immutable target, routing description,
required permission, ownership, dependency status, and whether the capability is
essential. Inspect linked KAs, Genie spaces, and nested supervisors as dependencies; do
not migrate them as separate resources under this workflow.

Record whether every known caller can use Agent mode. Capture stateful conversation,
streaming, authentication, and response-contract assumptions separately from the stable
saved configuration projection defined by [migration-protocol.md](migration-protocol.md).

## Topology design

Start from the legacy domain boundaries. Use existing Genie Agents as sub-agents when their
independent configuration, ownership, permissions, or validation boundary should remain.
Merge only capabilities that form one coherent root domain and remain within current
limits:

- attach eligible existing Genie Agents as sub-agents after verifying current preview,
  Agent-mode-only behavior, source, nesting, and run limits, cycle rules, permissions, and
  caller compatibility
- merge eligible Genie sources only when flattening does not duplicate tables, Metric
  Views, governed logic, or domain instructions
- map linked KAs through eligible managed volumes; read
  [ka-migration.md](ka-migration.md) for those source checks
- map direct volume tools to volume sources
- map supported MCP capabilities only after verifying the current Genie Agent and Unity
  Gateway contract
- translate routing descriptions into source descriptions and minimal global behavior

Do not simulate unsupported tool calls with prose. A nested supervisor is conditional when
each required child already has, or is separately migrated to, an eligible Genie Agent and
the resulting topology passes current checks. Creating or changing those child Agents is
not authorized by the root creation gate. Apps, serving endpoints, dashboards, arbitrary
code agents, or other non-equivalent tools are blockers unless current Genie Agent or MCP
capabilities provide a verified representation within the approved scope.

## Capability mapping

| SA tool or behavior | Candidate Genie Agent representation | Default | Required checks |
|---|---|---:|---|
| `genie_space` | Existing Genie Agent sub-agent, or merged structured sources when truly one domain | conditional | Prefer a sub-agent when independent ownership or context should remain; verify preview, Agent-mode caller compatibility, permissions, topology, and current limits before attaching |
| `knowledge_assistant` | Attach its eligible managed volumes | conditional | Apply the KA source checks; do not retain endpoint coupling or migrate the KA under root approval |
| `volume` | Volume source | direct | Managed volume, purpose description, permissions, limits |
| `uc_table`, `table`, `catalog`, or `schema` | Explicit tables or Metric Views | conditional | Narrow to intended governed sources; never attach an unbounded catalog by implication |
| `uc_function` | Supported Genie SQL function context or MCP tool | conditional | Semantics, input or output, permissions, and current Genie support are equivalent |
| `uc_connection` or `uc_mcp` | MCP service registered and governed through Unity Gateway | conditional | Current Genie Agent support, authentication, tool safety, and connection limit verified |
| Databricks-managed MCP connector | Genie Agent MCP connection | conditional | Connector availability, user OAuth, governance, and Agent-mode support verified |
| Web search | Current Genie Agent web-search capability | conditional | Cloud, region, compliance, data handling, and product availability verified |
| `vector_search_index` | No direct source mapping for replacement document Q&A | gap | Do not hide the loss; require a supported current equivalent or source migration |
| `app` | No equivalent source or tool behavior | gap | Requires an architecture outside this skill |
| `serving_endpoint` or custom code agent | No equivalent source or tool behavior | gap | Requires Agent Bricks or another code-agent design, which is out of scope |
| `dashboard` or `lakeview_dashboard` | Underlying governed data sources, not dashboard behavior | conditional | Valid only when the requirement is data Q&A rather than dashboard invocation or rendering |
| Nested `supervisor_agent` | Supported Genie Agent sub-agent topology when each required child has an equivalent Agent | conditional | Do not recursively flatten; separately migrate ineligible children, then verify nesting depth, run limits, cycles, permissions, and Agent-mode behavior |
| Routing instructions and tool descriptions | Source descriptions plus minimal global instruction | conditional | Revalidate every routing case; do not simulate missing tools with prose |
| SA examples and guidelines | Independent validation cases | direct | Test expected source or tool behavior without teaching the target the exact answer |
| Managed endpoint and caller contract | Genie Agent API or MCP contract | conditional | Repoint every known caller under a separate gate |
| Stateful conversations | New Genie Agent conversations | conditional | Existing conversation IDs and histories do not migrate; verify client state handling |
| Streaming responses | Genie Agent streaming format | conditional | Update and test parsers; never assume event compatibility |
| OBO authentication | Genie Agent run-as-user plus per-user source or MCP permissions | conditional | Validate every materially different persona |

## Build approval and verification

Use `SA topology rebuild` as the migration-card strategy. Add these items to Gate B:

- every existing sub-agent, immutable ID, routing guidance, ownership boundary, and required
  permission
- every merged source and the reason flattening preserves behavior
- every MCP connection and verified authentication contract
- current topology, cycle, nesting, run, source, and serialized-payload limit results
- evidence that each known caller supports the required operating mode

Approval creates only the one named replacement root and attaches only the approved
existing sub-agents. It does not authorize creating or updating a child Agent, migrating a
linked KA, registering an MCP service, or changing caller mode. Use the shared controlled-
rebuild envelope hash and complete read-back verification.

## Validation and availability checks

- Use Agent mode for every sub-agent routing or synthesis case because Chat mode does not
  exercise sub-agents. A Chat-mode caller is incompatible unless the approved design
  removes that dependency or caller migration is separately approved.
- Validate each required source, tool, route, cross-domain synthesis case, response
  contract, and materially different permission persona.
- Verify current maximum tables, Metric Views, volumes, MCP connections, sub-agents,
  nesting depth, per-question sub-agent runs, cycle rules, and serialized payload.
- Verify required previews, Agent-mode APIs, Lakebase, AI Functions, cloud, region,
  cross-Geo, compliance, OAuth, warehouse, Agent, Unity Catalog, volume, function, and
  connection permissions.
- Verify supported MCP services and whether configuration is available to `Genie Code CLI`
  through the Databricks CLI or API, or requires a bounded `Workspace Genie Code` handoff.
- Never flatten independent domains merely to avoid sub-agents, convert an unsupported
  tool into a textual promise, or treat successful root creation as behavioral parity.
