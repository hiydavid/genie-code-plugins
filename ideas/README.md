# Genie Code Plugin Ideas

Ideas for plugins, MCPs, tools, and other extensions that augment Genie One / Genie Agents,
targeting **Genie Code CLI** as the primary runtime and **Workspace Genie Code** as the
secondary runtime. These focus on product gaps not already covered by built-in Genie Code
skills, native Genie features, or the existing [`mcp-genie-agent-versioning`](../mcp/mcp-genie-agent-versioning/).

---

| # | Idea | Type | Status |
|---|---|---|---|
| [1](./01-multi-turn-eval.md) | Multi-Turn Conversation Evaluation | MCP | Designed |
| [2](./02-workspace-usage-analytics.md) | Workspace-Wide Usage Analytics | Genie Code CLI skill (Workspace fallback) + sibling app provisioning UC MVs (versioning-MCP bootstrap pattern) | Designed |
| [4](./04-agent-migration.md) | Agent Build, Migration & Portability | Genie Code CLI skill (Workspace fallback) | Designed |
| [5](./05-impact-analysis.md) | Multi-Agent Impact Analysis (UC Lineage) | MCP | Designed |
| [6](./06-agent-production-coach.md) | Agent Production Coach | Markdown playbooks → Genie Code CLI skill (Workspace fallback; optional diagnostic MCP later) | Designed |
| [7](./07-persistent-agent-memory.md) | Persistent Agent Memory (MemCurrent Implementation Kit) | Target-dependent: Genie Code CLI skill + MCP, or custom-agent skill + template (CLI / Workspace Genie Code) | Shaping |

## Prioritization Notes

- Item 2 was redesigned after research: all required data is plain SQL over system tables
  (billing, query history, audit logs), which Genie Code CLI can already run via the
  Databricks CLI and SQL warehouse (with Workspace Genie Code as fallback). It resolves to
  a Genie Code CLI skill (Workspace fallback) with curated SQL recipes plus a sibling
  Databricks App (sharing the versioning MCP's provisioning pattern) that bootstraps
  materialized views — the common "Agent index" below — with a thin optional MCP deferred
  until a non-CLI consumer exists.
- Several directions (analytics + impact analysis) share that "Agent index": a DAB job that
  periodically materializes per-space usage metrics (item 2) and agent metadata (item 5) to UC.
- Item 3 (Agent Comparison & Diff) shipped as the `diff_agent_versions` tool in
  [`mcp-genie-agent-versioning`](../mcp/mcp-genie-agent-versioning/); its design doc was removed
  once implemented.
- Item 4 resolves to a Genie Code CLI skill (with Workspace Genie Code fallback) shipping
  an executable script rather than an MCP.
- Item 6 is content-first: diagnosis protocol and playbooks as markdown, then the same
  files packaged as a Genie Code CLI skill (with Workspace Genie Code fallback). A thin
  diagnostic MCP is only in scope after native inspection proves insufficient. It sequences
  native Genie Code verbs (instructions, benchmarks, eval review); it does not re-implement
  them.
- Item 7 starts from the MemCurrent architecture. Its runtime primitives already ship as
  managed Agent Memory, and Workspace Genie Code has native personal memory; Genie Code CLI is
  separate and does not document equivalent cross-conversation memory. The target remains under
  discussion: a Genie Code CLI memory skill + MCP, a custom-agent implementation/evaluation
  skill, or a shared project-memory MCP for Workspace Genie Code. Reimplementing storage is
  out of scope.
- A custom slash-commands idea was dropped after research: Genie Code's slash commands
  are not user-extensible, and the underlying workflows are better served by Genie Code CLI
  skills with Workspace Genie Code fallback (items 2, 4, and 6).
- Several directions (analytics + impact analysis) could share a common "Agent index" that
  periodically crawls the workspace and materializes metadata to UC.
