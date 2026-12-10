# 1. Unified Trace Analytics & Multi-Turn Evaluation

**Working name:** `genie-trace-analytics-eval`  
**Proposed shape:** `Genie Code CLI` skill + deterministic local Python helpers (`Workspace Genie Code` fallback); optional companion DAB later for shared long-term rollups  
**Status:** Shaping — merges former Idea 1 (Multi-Turn Conversation Evaluation) and Idea 2 (Workspace-Wide Usage Analytics) around Unity Gateway unified tracing

---

## Why merge analytics and evaluation on unified traces

Earlier drafts split this into two heavy, disconnected architectures:
- an App MCP server that cloned Genie Agents and replayed synthetic conversations for multi-turn evaluation, and
- a separate sibling Databricks App bootstrapping Materialized Views over fragmented billing, audit, and query-history system tables.

With **Unity Gateway unified tracing** (and MLflow 3.16+ trace/session evaluation), real production requests, multi-turn conversations, tool/SQL calls, latency, failures, and token/usage signals converge into one trace surface. Both workflows now share the exact same foundation: **discovering, filtering, and querying unified traces**.

| Workflow | What the skill does over unified traces |
| --- | --- |
| **Usage, cost & health analytics** | Query unified traces (supplemented with bounded system-table SQL where needed) to rank Agents/endpoints by volume, active users, latency, error rate, feedback, and cost — turning raw telemetry into concrete triage recommendations. |
| **Trace-grounded multi-turn evaluation** | Select real multi-turn sessions from unified traces (e.g., error cohorts, high-latency threads, negative-feedback conversations, or sampled baselines) and run MLflow session-level and per-turn judges directly on those captured traces — zero replay warehouse cost and zero live-Agent mutation. |
| **Regression & A/B replay (optional)** | Harvest failing real sessions from unified traces into reproducible test scenarios, replay against a candidate Agent (Chat Conversation API or GA Agent Mode Responses API), and compare baseline vs. candidate MLflow runs. |

---

## Runtime & skill composition (`AGENTS.md` contract)

- **Primary runtime (`Genie Code CLI`):** Builds on built-in Databricks skills rather than reimplementing their procedures:
  - `databricks-core` — explicit `--profile <profile>`, CLI auth, `databricks experimental aitools tools query`
  - `databricks-unity-gateway` — Unity Gateway services, budgets, and unified trace discovery
  - `databricks-mlflow-tracing` — trace retrieval, `mlflow.trace.session` multi-turn reconstruction, and failure root-cause analysis
  - `databricks-mlflow-evaluation` — `mlflow.genai.evaluate()`, UC judge URIs (`databricks:/system.ai.<model>`), built-in session scorers, and custom `{{ conversation }}` judges
  - `databricks-unity-catalog` — bounded read-only system-table queries (`system.billing.usage`, `system.query.history`, `system.access.audit`, `system.access.assistant_events`) when complementing trace data
  - `databricks-genie-agents` — Agent inspection, Chat API, and GA Agent Mode Responses API (`/api/2.0/genie/agents/{SPACE_ID}/responses`)
- **Deterministic local Python:** Small stdlib/MLflow helper scripts handle trace filtering, session grouping, metric rollups, and scorecard diffs cleanly without dumping raw trace payloads into model context; stdout stays clean for interactive and headless (`genie exec`) runs.
- **Secondary runtime (`Workspace Genie Code`):** Never assumes a local terminal, local Python runtime, or `databricks` CLI. Falls back to bounded workspace SQL queries, Catalog Explorer, and MLflow UI / notebook evaluation templates under the invoking user's permissions.

---

## Core workflows

### 1. Discover & query unified traces

1. Confirm the active `--profile <profile>`, target workspace/catalog/schema, time window, and scope (specific Agent/service or workspace-wide fleet).
2. Locate the workspace's Unity Gateway unified trace tables / MLflow trace store and verify caller `SELECT` permissions (explicitly reporting missing grants rather than silently skipping).
3. Run **bounded, read-only** queries (explicit time filters, aggregates, and `LIMIT` clauses; never dump raw PII or unbounded trace bodies into context) to inspect traffic, group spans by session/conversation ID, and isolate candidate cohorts.

### 2. Fleet usage, cost & health triage (analytics)

Curated, bounded SQL recipes answer cross-Agent operational questions and hand off worst offenders to `databricks-genie-agents` or `genie-agent-optimization-loop`:

- **Adoption & volume:** Conversations, turns, and active users per Agent/service over time (including declining-usage detection).
- **Reliability & latency:** Error rates, failed SQL/tool spans, and p50/p95 end-to-end vs. warehouse latency.
- **Cost & compute attribution:** Token/gateway usage from unified traces combined with `system.billing.usage` (`billing_origin_product = 'GENIE'`, `usage_metadata.genie.surface`, `GENIE_FREE_USAGE` vs. Serverless Real-Time Inference SKUs joined to `system.billing.list_prices`) and per-space warehouse compute via `system.query.history.query_source.genie_space_id`.
- **Feedback & Genie Code surface signals:** Audit feedback events (`system.access.audit`, verifying live `service_name` — `'genie'` vs. `'aibiGenie'`) and `system.access.assistant_events` (Genie Code only).

### 3. Trace-grounded multi-turn evaluation (primary eval path)

Evaluate real multi-turn sessions pulled from unified traces using **MLflow 3.16+** contracts (`databricks-mlflow-evaluation`):

- **Session linkage:** Group multi-turn traces via `mlflow.trace.session` (or map Genie `conversation_id` to `session_id` via `mlflow.update_current_trace(session_id=...)` during replay).
- **Judge model URIs:** Use Unity Catalog judge URIs (`databricks:/system.ai.<model>`), not legacy serving endpoint names.
- **Built-in session scorers:** `ConversationCompleteness`, `UserFrustration`, `KnowledgeRetention`.
- **Custom Genie judges (`make_judge` over `{{ conversation }}`):**
  - **Context retention:** Did the Agent preserve filters, grains, entities, and time windows across follow-up turns?
  - **SQL & tool validity:** Were generated SQL queries, `search_context_files` volume citations, and `mcp_call` tool invocations valid and grounded in the question?
  - **Strict output types:** All judges emit `bool`, numeric scores, or `"yes"`/`"no"` (never `"pass"`/`"fail"` strings, which cast to `None` and drop from MLflow aggregate metrics).
- **Output:** Compact terminal scorecard (pass rates, failure clusters, top offending sessions, and links to MLflow trace/run IDs) ready for human review or handoff into `genie-agent-optimization-loop`.

### 4. Optional active replay & A/B comparison (v2 / opt-in)

When a team wants pre-deployment regression testing before mutating a live Agent:

- **Harvest from traces:** Convert failing multi-turn sessions discovered in Workflow 1–3 into versioned JSON scenario files.
- **Split replay vs. simulation explicitly:**
  - **Mode A — Scripted multi-turn replay:** Deterministic turn prompts with per-turn assertions (response type, expected columns/citations, tool calls) + session judges.
  - **Mode B — Persona/goal simulation:** Dynamic follow-ups driven by `ConversationSimulator` when testing open-ended conversational resilience.
- **Dual Genie API support:** Support both Chat-mode Conversation API (`start-conversation` / `messages`) and GA **Agent Mode Responses API** (`POST /api/2.0/genie/agents/{SPACE_ID}/responses` with `conversation_id`, `STANDARD` / `FLASH`, UC volumes, and MCP tools).
- **Clone isolation & composition:** Optionally clone to a short-lived space (accounting for async UC volume indexing when volumes are attached) and compose with [`mcp-genie-agent-versioning`](../mcp/mcp-genie-agent-versioning/) and [`genie-agent-optimization-loop`](../skills/genie-agent-optimization-loop/) rather than duplicating snapshot/edit/rollback logic.

---

## Optional companion DAB for shared / long-term analytics (not an App)

Do **not** deploy a sibling Databricks App just to run DDL, and do **not** rely on pure Materialized Views over read-only Delta Sharing system tables for >365-day retention (without row tracking/CDF, MVs full-refresh and drop aged-out history).

When teams need delegated non-admin access or >365-day retention, provide an optional lightweight **DAB** (`databricks-dabs`):

1. A scheduled `sql_task` job under `run_as` (service principal or account group) executing incremental `MERGE` rollups from unified traces + system tables (plus `list-spaces` title metadata) into a governed UC Delta table.
2. A **UC Metric View** (`databricks-metric-views`) exposing governed fleet KPIs so Genie One and analysts share one definition.
3. An optional **AI/BI Dashboard** (`databricks-aibi-dashboards`) for executive visibility.

---

## Explicitly out of scope

- Building a long-lived Databricks App MCP server for synchronous multi-turn eval (HTTP timeout mismatch) or DDL bootstrapping.
- Reimplementing Agent config versioning, diffing, rollback, or single-turn optimization loops (already covered by [`mcp-genie-agent-versioning`](../mcp/mcp-genie-agent-versioning/) and [`genie-agent-optimization-loop`](../skills/genie-agent-optimization-loop/)).
- Rebuilding native account-level Genie budget controls and alerts.

---

## Open verification items before building

1. **Unity Gateway unified trace schema:** Confirm exact UC table names, span/attribute fields, retention window, and `genie_space_id` / `conversation_id` / `session_id` mapping once unified tracing is live in the target workspace.
2. **Trace-to-MLflow evaluation bridge:** Verify the cleanest path from Unity Gateway unified trace tables into `mlflow.genai.evaluate()` (direct UC trace query / `mlflow.search_traces()` vs. lightweight session extraction into an eval dataset).
3. **Permission & graceful degradation matrix:** Confirm minimum UC grants for unified traces vs. `system.billing.usage`, `system.query.history`, and `system.access.audit`, and verify live `service_name` (`'genie'` vs. `'aibiGenie'`) for audit fallbacks.
4. **Volume-backed clone readiness (if Mode A/B replay is enabled):** Confirm how to detect completion of asynchronous UC volume indexing after cloning a document-backed Genie Agent.
