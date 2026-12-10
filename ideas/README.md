# Genie Code Plugin Ideas

Ideas for plugins, MCPs, tools, and other extensions that augment Genie One / Genie Agents,
targeting **Genie Code CLI** as the primary runtime and **Workspace Genie Code** as the
secondary runtime. These focus on genuine product gaps not already covered by built-in
Databricks skills, native Genie features, or existing plugins in this repository.

---

| # | Idea | Type | Status |
| --- | --- | --- | --- |
| [1](./01-unified-trace-analytics-and-eval.md) | Unified Trace Analytics & Multi-Turn Evaluation | Genie Code CLI skill + local Python helpers (`Workspace Genie Code` fallback; optional companion DAB later) | Core skill shipped as [`genie-trace-analytics-eval`](../skills/genie-trace-analytics-eval/); replay and DAB deferred |
| [2](./02-genie-agent-build.md) | Genie Agent Build (`genie-agent-build`) | Genie Code CLI skill + stdlib Python compiler (`Workspace Genie Code` fallback) | Designed |

## Prioritization & History Notes

- **Item 1 (`01-unified-trace-analytics-and-eval.md`)** merges the former *Multi-Turn Conversation Evaluation* (old Idea 1) and *Workspace-Wide Usage Analytics* (old Idea 2) around **Unity Gateway unified tracing**. Querying unified traces supplies both workspace-wide usage/cost/latency/error triage and trace-grounded MLflow 3.16+ multi-turn session evaluation in a single `Genie Code CLI` skill—replacing the earlier Databricks App MCP and sibling MV-bootstrapping App designs.
- **Item 2 (`02-genie-agent-build.md`)** narrows and renames the former *Agent Build, Migration & Portability* (old Idea 4) to avoid colliding with the shipped [`legacy-agent-to-genie-migration`](../skills/legacy-agent-to-genie-migration/) skill, flips it to `Genie Code CLI` primary / `Workspace Genie Code` secondary, and updates platform details for CLI `v1.30.0` (50 data sources, 10 UC volumes, inline YAML `serialized_space`, and Private Preview `resources.genie_agents`).
- **Shipped:**
  - The core of *Unified Trace Analytics & Multi-Turn Evaluation* shipped as [`genie-trace-analytics-eval`](../skills/genie-trace-analytics-eval/), covering bounded analytics, cohort extraction, and precomputed MLflow evaluation. Live replay and the optional companion DAB remain deferred.
  - *Agent Comparison & Diff* (former Idea 3) shipped as `diff_agent_versions` in [`mcp-genie-agent-versioning`](../mcp/mcp-genie-agent-versioning/).
- **Dropped after review:**
  - *Multi-Agent Impact Analysis* (former Idea 5) — removed (overbuilt as an App MCP; invalid `CAN VIEW` assumption because `include_serialized_space=true` requires `CAN EDIT`).
  - *Agent Production Coach* (former Idea 6) — removed (~70–80% superseded by `databricks-genie-agents`, [`genie-ontology-readiness`](../skills/genie-ontology-readiness/), and [`genie-agent-optimization-loop`](../skills/genie-agent-optimization-loop/)).
  - *Persistent Agent Memory* (former Idea 7) — removed (host CLI/Workspace memory adapters lack lifecycle hooks and overlap `AGENTS.md` / native memory; managed Agent Memory APIs not yet documented in built-in Databricks skills).
  - *Custom slash commands* — dropped earlier (Genie Code slash commands are not user-extensible; workflows belong in skills).
