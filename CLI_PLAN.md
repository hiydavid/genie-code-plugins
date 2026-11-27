# Plan: Genie Code CLI Primary, Workspace Genie Code Secondary

This plan outlines the changes needed to make `genie-code-plugins` **Genie Code CLI–first**, while keeping **Workspace Genie Code** supported as a secondary runtime.

---

## 1. Repository Root & Discovery Conventions

**Files:** `README.md`, plus new root files (`AGENTS.md`, optional `.agents/skills/`).

- **Reposition [`README.md`](./README.md):**
  - State **Genie Code CLI** as primary and **Workspace Genie Code** as secondary.
  - Flip setup instructions so Genie Code CLI comes first:
    - **Skills (Primary — CLI):** `~/.genie/skills/<skill>/` (personal) or `.agents/skills/<skill>/` (repo-shared); note built-in system skills in `~/.genie/skills/.system/`.
    - **Skills (Secondary — Workspace):** `Workspace/.assistant/skills/` or `/Users/{username}/.assistant/skills/`.
    - **MCP (Primary — CLI):** `genie mcp add` / `~/.genie/config.toml` registration before Workspace UI setup.
    - **Instructions (Primary — CLI):** `AGENTS.md` (repo) / `~/.genie/AGENTS.md` (personal) before Workspace `.assistant_instructions.md` / `.assistant_workspace_instructions.md`.
  - Add a **Runtime Compatibility Matrix** table summarizing Primary vs. Secondary support for every MCP and skill.
- **Add repo-level `AGENTS.md`:** Document the project's CLI-first contract for contributors and agents (prefer `databricks` CLI + explicit profiles, bounded local scripts, clean stdout for `genie exec` / `--json`, graceful fallback to Workspace Genie Code where no terminal/CLI exists).
- **Optional in-repo skill discovery:** Add symlinks under `.agents/skills/` pointing to `../../skills/*` (or a small install helper script under `scripts/`) so cloning or opening the repo in Genie Code CLI makes all skills usable immediately.

---

## 2. `mcp/mcp-genie-agent-versioning`

**Files:** [`mcp/mcp-genie-agent-versioning/README.md`](./mcp/mcp-genie-agent-versioning/README.md), [`server/main.py`](./mcp/mcp-genie-agent-versioning/server/main.py), [`server/auth.py`](./mcp/mcp-genie-agent-versioning/server/auth.py), [`server/app.py`](./mcp/mcp-genie-agent-versioning/server/app.py), [`server/tools.py`](./mcp/mcp-genie-agent-versioning/server/tools.py), [`pyproject.toml`](./mcp/mcp-genie-agent-versioning/pyproject.toml).

Currently this MCP is built and documented strictly as a **Databricks App** consumed from the **Workspace Genie Code browser UI** (CORS preflight + `X-Forwarded-Access-Token` OBO + `.assistant_*instructions.md`).

- **Docs & Instructions (Required):**
  - Reorder **Connect Genie Code** in `mcp/mcp-genie-agent-versioning/README.md`:
    1. **Primary — Genie Code CLI:** Register the deployed Databricks App MCP endpoint (`https://<app-url>/mcp`) via `genie mcp add` (or `~/.genie/config.toml`) and add the persistent save-before-edit instruction to `AGENTS.md` / `~/.genie/AGENTS.md`.
    2. **Secondary — Workspace Genie Code:** Keep the existing Genie Code UI (`Genie Code settings → MCP Servers → Custom MCP server`) and `.assistant_instructions.md` / `.assistant_workspace_instructions.md` instructions.
  - Clarify in `README.md` and `server/app.py` that CORS middleware exists specifically for the secondary Workspace browser client.
  - Make error strings in `server/auth.py` and `server/tools.py` client-agnostic (avoid assuming the Workspace UI).
- **Optional Local `stdio` Mode for Genie Code CLI:**
  - `server/auth.py` already falls back to `WorkspaceClient()` outside a Databricks App, and `server/app.py` exposes `mcp_server = FastMCP(...)`.
  - Adding a `--transport stdio` mode (e.g., `python -m server.main --transport stdio` + a console entrypoint in `pyproject.toml`) lets solo Genie Code CLI users run the MCP locally using their active Databricks CLI profile (`DATABRICKS_CONFIG_PROFILE`, `HISTORY_CATALOG`, `SQL_WAREHOUSE_ID`) with zero Databricks App deployment, while keeping Databricks Apps HTTP + OBO for multi-user teams and Workspace Genie Code.
  - Requires deciding how local UC table bootstrap works (pointing at an already-provisioned table vs. an opt-in `--bootstrap` / `BOOTSTRAP_ON_START=true` flag) and adding unit tests for the stdio entrypoint.

---

## 3. `skills/genie-ontology-readiness`

**Files:** [`skills/genie-ontology-readiness/SKILL.md`](./skills/genie-ontology-readiness/SKILL.md), [`references/evidence-collection.md`](./skills/genie-ontology-readiness/references/evidence-collection.md), [`references/inspection-queries.md`](./skills/genie-ontology-readiness/references/inspection-queries.md), [`references/remediation-playbook.md`](./skills/genie-ontology-readiness/references/remediation-playbook.md), plus new `agents/openai.yaml`.

Currently explicitly targets **Workspace Genie Code** primary and Claude Code / Cursor secondary, and does not mention Genie Code CLI.

- **`SKILL.md`:**
  - Rewrite **Runtime** to lead with **Genie Code CLI**: leverage pre-installed `~/.genie/skills/.system/` skills (`databricks-core`, `databricks-data-discovery`, `databricks-unity-catalog`, `databricks-metric-views`, `databricks-genie-agents`), explicit `--profile`, SQL warehouse execution, Genie One MCP when configured, and `databricks genie ask` (CLI v1.9.0+).
  - Move **Workspace Genie Code (Agent mode)** to secondary (native workspace tools, no guaranteed terminal/CLI, Genie One MCP or Genie One UI fallback), and mention other CLI agents (Claude Code, Cursor) as compatible alternatives.
  - Update the **Readiness Card** header from `running in <Genie Code | Claude Code | Cursor>` to `running in <Genie Code CLI | Workspace Genie Code | Other CLI>`.
  - Add terminal/headless output guidance (print card directly to terminal; clean stdout for `genie exec` / `--json`; write a file only when asked).
- **`references/evidence-collection.md`:**
  - Flip **Runtime and routing** so **Genie Code CLI** is first and **Workspace Genie Code** is second.
- **`references/remediation-playbook.md`:**
  - Clarify Workspace-only vs. CLI actions (for example, drafting Pages natively is a Workspace Genie Code UI capability; in Genie Code CLI, draft Markdown content and hand off or apply CLI-supported metadata/Metric View/UC changes via sibling skills).
- **`references/inspection-queries.md`:**
  - Lead with CLI SQL execution (`databricks` CLI / warehouse) and keep Workspace SQL execution as secondary.
- **Add `agents/openai.yaml`:** Bring parity with `genie-agent-optimization-loop` and `genie-deep-research`.

---

## 4. `skills/genie-agent-optimization-loop`

**Files:** [`skills/genie-agent-optimization-loop/SKILL.md`](./skills/genie-agent-optimization-loop/SKILL.md), [`references/optimization-protocol.md`](./skills/genie-agent-optimization-loop/references/optimization-protocol.md), [`agents/openai.yaml`](./skills/genie-agent-optimization-loop/agents/openai.yaml).

- **`SKILL.md`:**
  - Update **Runtime and scope** to explicitly name **Genie Code CLI** as primary (built-in `databricks-core` + `databricks-genie-agents`, explicit `--profile` on every command, local Python for deterministic canonical SHA-256 hashing and JSON diffing, optional `mcp-genie-agent-versioning`) and **Workspace Genie Code** as secondary (native tools, no terminal/CLI assumed).
  - Clarify CLI invocation alongside `/goal`: keep `/goal` for bounded interactive loops, and document headless / multi-session CLI invocation (`genie exec` + resuming by explicit `run_id` from the UC ledger).
- **`references/optimization-protocol.md`:**
  - Replace generic "In a current CLI runtime" phrasing with explicit **Genie Code CLI** guidance (and Workspace Genie Code fallback).
  - Note terminal/headless output formatting for the final audit report.
- **`agents/openai.yaml`:**
  - Keep the `/goal` default prompt aligned with Genie Code CLI (optionally include a `<profile>` placeholder or note active Databricks profile).

---

## 5. `skills/genie-deep-research` & `ideas/`

- **[`skills/genie-deep-research/SKILL.md`](./skills/genie-deep-research/SKILL.md):** Already Genie Code CLI primary and Workspace Genie Code secondary — only needs a light consistency pass for terminology (`Genie Code CLI` / `Workspace Genie Code`) and shared metadata conventions.
- **[`ideas/README.md`](./ideas/README.md)** (and optionally individual `ideas/*.md` docs): Update default target labels from "Genie Code workspace skill" to "Genie Code CLI skill (with Workspace fallback)" so planned plugins follow the new direction.

---

## Execution Steps

1. **Confirm open decisions** (below).
2. **Update repo root** — update `README.md`, add `AGENTS.md`, and optionally wire `.agents/skills/` discovery.
3. **Update `skills/genie-ontology-readiness`** — reframe `SKILL.md` and `references/` to CLI-primary / Workspace-secondary, add `agents/openai.yaml`.
4. **Update `skills/genie-agent-optimization-loop` & normalize `skills/genie-deep-research`** — align runtime priority, terminology, headless CLI behavior, and `agents/openai.yaml` across all three skills.
5. **Update `mcp/mcp-genie-agent-versioning`** — update docs/instructions for Genie Code CLI primary + Workspace secondary, make auth/tool error text runtime-agnostic, and (if approved) implement + test local `stdio` transport mode.
6. **Align `ideas/README.md`** (if in scope).
7. **Verify** — run `pytest`, `ruff`, and `pyright` in `mcp/mcp-genie-agent-versioning`, verify all internal Markdown links and YAML frontmatter across `skills/`, and review `git diff`.

---

## Open Decisions Before Implementing

1. **`mcp-genie-agent-versioning` transport:** Update docs/instructions only (connecting Genie Code CLI to the deployed Databricks App), or also add a **local `stdio` mode** so CLI users can run it locally with their Databricks CLI profile without deploying an App?
2. **In-repo skill discovery:** Add symlinks under `.agents/skills/` (so cloning the repo auto-exposes the skills to Genie Code CLI), or keep skills strictly under `skills/` with install instructions?
3. **`ideas/` folder:** Update `ideas/README.md` (and individual idea docs) to reflect CLI-primary, or leave `ideas/` untouched for now?
