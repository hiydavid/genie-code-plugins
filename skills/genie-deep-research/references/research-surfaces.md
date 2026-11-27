# Research Surfaces and Worker Contracts

Use this reference when planning Databricks, hybrid, or multi-agent research tracks in
Genie Code CLI (or Workspace Genie Code).

## Surface detection and fallback matrix

Check what works before committing to a multi-track plan:

| Evidence lane | Primary surface | Fallback surface | Common limits to record |
|---|---|---|---|
| Public web & docs | Native web search (when enabled) | `curl` / `gh` / configured fetch or browser MCP; for Databricks docs check `https://docs.databricks.com/llms.txt` or sitemap URLs directly | Web search is disabled in Genie Code CLI on Compliance Security Profile workspaces; local sandboxes or corporate proxies may block `curl` |
| Local repo & Git | Local file search, `git log`, `git show`, `rg` | Direct file reads of key manifests (`databricks.yml`, `pyproject.toml`, `SKILL.md`) | Uncommitted local changes may differ from remote main |
| Unity Catalog & Lakehouse | Read-only SQL via Databricks CLI / warehouse (`INFORMATION_SCHEMA`, `system.*`, Metric Views) | `databricks` CLI metadata commands (`tables`, `schemas`, `catalogs`, `jobs`, `pipelines`) | Results reflect only the invoking user's UC grants; no warehouse access limits SQL checks |
| Genie One & Ontology | Genie One MCP (`system.ai.genie_one_mcp`) — returns answers plus cited source deep links | `databricks genie ask --output json` (check answer text for embedded links), or workspace UI | MCP bearer tokens expire with `401` mid-session; `databricks genie ask` needs Databricks CLI v1.9+ |
| Parallel execution | Native read-only subagent spawning (when enabled in runtime/config) | Parallel read-only tool calls, or sequential tracks in the main session | Subagent count multiplies Unity Gateway token usage; keep briefs compact |

## Primary-source hierarchy

When sources disagree, prefer the primary authority for that claim and record the
conflict in **Unresolved**:

1. **Public / vendor claims:** official docs, API specs, changelogs/release notes, source
   repos, and peer-reviewed papers over blog posts or search snippets.
2. **Codebase claims:** exact file contents, line numbers, lockfiles, and Git commits over
   README prose or comments.
3. **Databricks / data claims:** live `INFORMATION_SCHEMA` / `DESCRIBE` metadata, governed
   Metric View YAML, bounded SQL aggregates, and system tables (`system.query.history`,
   `system.access.table_lineage`, `system.billing.usage`, `system.access.audit`) over
   inferred table names or stale documentation.
4. **Business definitions:** published Genie Ontology Pages, owner-reviewed comments or
   Wikis, and certified assets (`system.certification_status = 'certified'`) over uncertified
   dashboards or ad-hoc queries.

## Subagent / track brief template

Keep each worker tightly scoped so large context windows (e.g., 872K tokens) do not turn
into unnecessary Unity Gateway spend:

```text
Track: <non-overlapping sub-question>
Lane: <external | local-code | databricks-uc | genie-one>
Scope: <exact repos, catalogs/schemas, doc domains, or time frame>
Budget: at most <8-12> searches or tool calls
Rules:
- Read-only only. Bound all SQL with LIMIT and time filters.
- Never put internal schema names, code, or data values into public web searches.
- Verify key numbers/claims against primary sources; quote exact outputs or file:line.
- Stop at budget and return partial verified findings plus remaining gaps.
Return format:
1. Verified findings (bullet list with inline citations + exact quotes/numbers/commands)
2. Conflicting or uncertain points
3. Scope actually checked
4. Remaining gaps (if budget hit or surface blocked)
```

## Bounded Databricks inspection rules

- Always include explicit `LIMIT` clauses and time windows when querying system tables
  (for example `WHERE start_time >= current_timestamp() - INTERVAL 7 DAYS LIMIT 100`).
- Prefer aggregates (`COUNT`, `MIN`, `MAX`, distinct counts, null rates) over raw row
  samples—never sample raw PII or sensitive columns just to verify schema presence.
- If a Databricks MCP call fails with `401`, stop retrying that MCP surface, note the
  expired token in **Unresolved**, and fall back to `databricks` CLI or local evidence if
  sufficient.
- Never extrapolate a scoped search into an estate-wide claim; copy the exact catalogs,
  schemas, repos, and time windows checked into **Scope searched**.

## Terminal and headless output conventions

- **Interactive Genie Code CLI:** Print the complete report directly in the terminal. Use
  Markdown tables and Mermaid diagrams where they clarify comparisons or lineage (rendered
  natively in the CLI TUI).
- **Headless (`genie exec`):** Emit clean output to stdout. If the caller passes `--json`
  or `--output-schema`, conform strictly to that structure and skip conversational framing.
- **Saving to a file:** Create a `.md` file only when the user explicitly requests one or
  supplies a path, avoiding accidental dirty files in Git repositories.
