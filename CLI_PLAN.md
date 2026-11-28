# Plan: Genie Code CLI Primary, Workspace Genie Code Secondary

This plan outlines the changes needed to make `genie-code-plugins` **Genie Code CLI–first**, while keeping **Workspace Genie Code** supported as a secondary runtime.

---

## 1. [Done] Repository Root & Discovery Conventions

**Files:** [`README.md`](./README.md), [`AGENTS.md`](./AGENTS.md) (`.agents/skills/` symlinks intentionally skipped).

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

## 2. [Deferred] `mcp/mcp-genie-agent-versioning`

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

## 3. [Done] `skills/genie-ontology-readiness`

**Files:** [`skills/genie-ontology-readiness/SKILL.md`](./skills/genie-ontology-readiness/SKILL.md), [`references/evidence-collection.md`](./skills/genie-ontology-readiness/references/evidence-collection.md), [`references/inspection-queries.md`](./skills/genie-ontology-readiness/references/inspection-queries.md), [`references/remediation-playbook.md`](./skills/genie-ontology-readiness/references/remediation-playbook.md), [`agents/openai.yaml`](./skills/genie-ontology-readiness/agents/openai.yaml).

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

## 4. [Done] `skills/genie-agent-optimization-loop`

**Files:** [`skills/genie-agent-optimization-loop/SKILL.md`](./skills/genie-agent-optimization-loop/SKILL.md), [`references/optimization-protocol.md`](./skills/genie-agent-optimization-loop/references/optimization-protocol.md), [`references/uc-artifacts.md`](./skills/genie-agent-optimization-loop/references/uc-artifacts.md), [`agents/openai.yaml`](./skills/genie-agent-optimization-loop/agents/openai.yaml).

- **`SKILL.md`:**
  - Update **Runtime and scope** to explicitly name **Genie Code CLI** as primary (built-in `databricks-core` + `databricks-genie-agents`, explicit `--profile` on every command, local Python for deterministic canonical SHA-256 hashing and JSON diffing, optional `mcp-genie-agent-versioning`) and **Workspace Genie Code** as secondary (native tools, no terminal/CLI assumed).
  - Clarify CLI invocation alongside `/goal`: keep `/goal` for bounded interactive loops, and document headless / multi-session CLI invocation (`genie exec` + resuming by explicit `run_id` from the UC ledger).
- **`references/optimization-protocol.md`:**
  - Replace generic "In a current CLI runtime" phrasing with explicit **Genie Code CLI** guidance (and Workspace Genie Code fallback).
  - Note terminal/headless output formatting for the final audit report.
- **`agents/openai.yaml`:**
  - Keep the `/goal` default prompt aligned with Genie Code CLI (optionally include a `<profile>` placeholder or note active Databricks profile).

---

## 5. [Done] `skills/genie-deep-research` (initial CLI pass) & `ideas/` (focused scope: `ideas/README.md` only)

- **`skills/genie-deep-research/SKILL.md`:** Completed initial terminology consistency pass (`Genie Code CLI` / `Workspace Genie Code`) and shared metadata conventions. Superseded by Section 6 below to specialize and rename the skill to `databricks-architecture-plan`.
- **[`ideas/README.md`](./ideas/README.md)** (focused scope — `ideas/README.md` only; individual `ideas/0*.md` docs left unchanged): Update default target labels from "Genie Code workspace skill" to "Genie Code CLI skill (with Workspace fallback)" so planned plugins follow the new direction.

---

## 6. [Done] Evolve `skills/genie-deep-research` -> `skills/databricks-architecture-plan`

**Files:** Replaced `skills/genie-deep-research/` with [`skills/databricks-architecture-plan/`](./skills/databricks-architecture-plan/) ([`SKILL.md`](./skills/databricks-architecture-plan/SKILL.md), `references/research-surfaces.md` and `references/architecture-planning-playbook.md` — later consolidated into [`references/research-lanes.md`](./skills/databricks-architecture-plan/references/research-lanes.md) and [`references/output-template.md`](./skills/databricks-architecture-plan/references/output-template.md), [`scripts/ref_arch_lookup.py`](./skills/databricks-architecture-plan/scripts/ref_arch_lookup.py), [`tests/test_ref_arch_lookup.py`](./skills/databricks-architecture-plan/tests/test_ref_arch_lookup.py), [`agents/openai.yaml`](./skills/databricks-architecture-plan/agents/openai.yaml)), and updated [`README.md`](./README.md).

Currently `genie-deep-research` is mostly a generic multi-track research harness with Databricks surface wiring. Refocus and rename it to **`databricks-architecture-plan`** so it acts as a specialized, strictly read-only **Databricks project & architecture planning research skill** that triangulates official industry blueprints and platform maturity against the user's live workspace/Unity Catalog estate and local repository.

- **Primary source — Databricks Reference Architecture Explorer (`databricks-industry-solutions.github.io/databricks-reference-architecture/app/`):**
  - The static site serves machine-readable JSON/YAML directly alongside `app/index.html` (no browser required):
    - `architectures/manifest.json` — index of all 70 industry boards (`id`, `label`, `built`).
    - `architectures/<id>.yaml` — structured blueprint (`sources` with batch/stream `data_out` volumes & intervals, `cloud_integrations`, `pipelines`, `medallion` Bronze/Silver/Gold, `consumers`, `agent_usecases` with KPIs/questions/components, `citation_index`).
    - `resources/*.json` — `connectors.json` (Lakeflow Connect), `accelerators.json` (Solution Accelerators), `stages.json` (GA/Preview/Beta), `regions.json` (cloud/region availability), `platform_docs.json`, `links.json`, `references.json`.
  - **Access priority in Genie Code CLI:** (1) upstream `arch-explorer` MCP server (`list_industries`, `search_architectures`, `get_architecture`, `list_resources`) if configured; (2) direct HTTPS lookup via bundled local script `scripts/ref_arch_lookup.py`; (3) graceful skip + gap note in **Unresolved** when outbound network is blocked (e.g., Compliance Security Profile or restricted proxy).
  - **Access priority in Workspace Genie Code:** (1) `arch-explorer` custom MCP server if configured; (2) native workspace inspection + available doc/web tools, recording unavailable Reference Architecture lookup cleanly in **Unresolved** (never assuming a local terminal, Python runtime, or CLI).
  - **Industry selection:** Automatically select the **closest industry match** from `manifest.json` (or up to 2 adjacent industries when a project clearly spans verticals), proceed without blocking on a confirmation prompt, and explicitly note the chosen board, interactive viewer deep link (`?industry=<id>&cloud=<aws|azure|gcp>`), and close alternatives in the report.
- **Four parallel read-only research lanes:**
  1. **Industry Reference Architecture & Accelerators:** Selected industry board(s), domain sources/formats, medallion layers, Lakeflow Connect connectors, Genie/AI agent use cases, and matching Databricks Solution Accelerators.
  2. **Platform Fit, Cloud/Region & Maturity:** AWS/Azure/GCP parity, GA vs. Public Preview / Beta status (`stages.json`, `regions.json`, `https://docs.databricks.com/llms.txt`, official release notes), and security/compliance constraints.
  3. **Live Workspace & Unity Catalog Reality:** Bounded read-only inspection (`SELECT`, `SHOW`, `DESCRIBE` with explicit `LIMIT` and time filters) via explicit `--profile <profile>` and built-in `~/.genie/skills/.system/` skills (`databricks-core`, `databricks-unity-catalog`, `databricks-data-discovery`, `databricks-metric-views`, `databricks-genie-agents`), plus Genie One MCP (`system.ai.genie_one_mcp`) or `databricks genie ask` when relevant, to map **reuse vs. net-new** across existing catalogs/tables, SQL warehouses, Metric Views, Genie Spaces, and `system.*` signals.
  4. **Local Repo & Delivery Conventions:** Inspect working repository files (`databricks.yml` / DABs, Terraform, CI/CD, notebooks/pipelines, internal ADRs) to align the architecture with existing team deployment standards.
- **Deterministic local helper (`scripts/ref_arch_lookup.py`):**
  - Lightweight, read-only Python CLI (stdlib + `pyyaml`) for **Genie Code CLI** supporting `--list`, `--search <query>`, and `--industry <id> --cloud <aws|azure|gcp> [--region <region>]`.
  - Parses ~50 KB industry YAML and ~222 KB `regions.json` deterministically and outputs a compact JSON/Markdown summary so raw payloads do not bloat agent context.
- **Output contract & safety guardrails:**
  - Preserve strict read-only behavior, no internal catalog/table/code leakage into public searches, untrusted-evidence handling, honest permission/CSP gap reporting, and clean terminal / headless (`genie exec`, `--json`, `--output-schema`) stdout with no unsolicited files.
  - Report structure: **Top-line recommendation**, **Target architecture** (Mermaid diagram + interactive Reference Architecture viewer link noting adaptations), **Reuse vs. net-new matrix**, **Key Databricks design decisions & trade-offs** (ingestion, Lakeflow Spark Declarative Pipelines vs. Jobs, Serverless vs. Classic, Unity Catalog governance, AI/BI / Metric Views / Genie / Mosaic AI / Apps), **Cloud, region, maturity & compliance flags**, **Solution Accelerators & phased implementation roadmap**, **Scope searched**, and **Unresolved**.
- **Metadata & docs updates:**
  - Set `name: databricks-architecture-plan` and `metadata.parent: databricks-core` in `SKILL.md`, update `agents/openai.yaml` (`display_name`, `short_description`, `default_prompt`), and update [`README.md`](./README.md) (Runtime Compatibility Matrix and Agent Skills table).

---

## 7. [Done] `skills/databricks-architecture-plan` — Implementation Detail via Databricks-Authored Skills & Official Docs

**Files:** [`skills/databricks-architecture-plan/SKILL.md`](./skills/databricks-architecture-plan/SKILL.md), `references/research-surfaces.md` and `references/architecture-planning-playbook.md` (later consolidated into [`references/research-lanes.md`](./skills/databricks-architecture-plan/references/research-lanes.md) and [`references/output-template.md`](./skills/databricks-architecture-plan/references/output-template.md)), [`skills/databricks-architecture-plan/agents/openai.yaml`](./skills/databricks-architecture-plan/agents/openai.yaml), [`skills/databricks-architecture-plan/scripts/ref_arch_lookup.py`](./skills/databricks-architecture-plan/scripts/ref_arch_lookup.py), [`skills/databricks-architecture-plan/tests/test_ref_arch_lookup.py`](./skills/databricks-architecture-plan/tests/test_ref_arch_lookup.py).

Currently `databricks-architecture-plan` uses built-in `~/.genie/skills/.system/` skills mostly for live workspace inspection (Lane 3) and `docs.databricks.com/llms.txt` mostly for cloud parity and GA/Preview maturity (Lane 2). Extend the skill so plans are grounded in **implementation-level detail**—exact APIs, DABs resource schemas, Lakeflow syntax, Serverless constraints, auth patterns, and downstream execution skills.

- **Broaden Lane 2 into Platform Fit, Official Docs & Implementation Detail:**
  - **Databricks-authored agent skills lookup (read-only):**
    - In **Genie Code CLI**, dynamically discover and read relevant locally installed Databricks-authored skills (`~/.genie/skills/.system/`, `~/.databricks/aitools/skills/` installed via `databricks aitools install`, plus any configured Databricks Skills MCP or Unity Gateway skills) matching the planned stack (DABs, Lakeflow Spark Declarative Pipelines, Lakeflow Connect / Zerobus, Unity Catalog, Metric Views, Genie Agents, Databricks Apps, Vector Search / Mosaic AI, MLflow, AI/BI Dashboards). Reading local skill files is 100% read-only and still provides authoritative Databricks implementation patterns even when outbound web is blocked by Compliance Security Profile (CSP).
    - In **Workspace Genie Code**, use available workspace/Unity Gateway skills or Databricks Skills / Docs MCP when configured, never assuming local filesystem paths or CLI access.
  - **Official Databricks documentation deep-dive:**
    - Prefer a configured **Databricks Docs MCP server** first, then cloud-specific `docs.databricks.com` URLs surfaced from Reference Architecture metadata (`platform_docs.json` / `links.json`) and `https://docs.databricks.com/llms.txt`, verifying concrete critical-path prerequisites (connector CDC limits, Serverless compatibility, UC grant requirements, OBO vs. service-principal auth, DABs resource definitions).
- **Update `references/research-surfaces.md` (now [`references/research-lanes.md`](./skills/databricks-architecture-plan/references/research-lanes.md)):**
  - Add **Databricks-authored skills** and **Databricks Docs MCP** to the Surface Detection & Fallback Matrix.
  - Update the **Primary-source hierarchy** to place official Databricks documentation (`docs.databricks.com` / Docs MCP) and Databricks-authored agent skills ahead of Reference Architecture Explorer metadata for implementation syntax and constraints.
- **Update `references/architecture-planning-playbook.md` (now [`references/output-template.md`](./skills/databricks-architecture-plan/references/output-template.md)) & [`SKILL.md`](./skills/databricks-architecture-plan/SKILL.md):**
  - Add a compact **Implementation Blueprint & Skill Handoff** table inside the Phased Roadmap section mapping each major component/phase -> verified implementation detail & prerequisite (cited to official docs or Databricks-authored skill) -> exact Databricks-authored or sibling skill to invoke during build.
  - Record inspected Databricks-authored skills and official doc pages in **Scope searched** (and any unavailable Docs/Skills surfaces in **Unresolved**).
- **Enhance [`scripts/ref_arch_lookup.py`](./skills/databricks-architecture-plan/scripts/ref_arch_lookup.py) & [`tests/test_ref_arch_lookup.py`](./skills/databricks-architecture-plan/tests/test_ref_arch_lookup.py):**
  - Resolve cloud-specific component documentation URLs from `resources/links.json` for matched tiles (filtered to the selected `--cloud`) so Lane 2 receives direct `docs.databricks.com` implementation links without extra search hops; keep output compact and add offline unit tests covering `links.json` resolution.

---

## Execution Steps

- [x] 1. **Confirm open decisions** (below; `mcp-genie-agent-versioning` deferred).
- [x] 2. **Update repo root** — update `README.md`, add `AGENTS.md` (`.agents/skills/` symlinks intentionally skipped).
- [x] 3. **Update `skills/genie-ontology-readiness`** — reframe `SKILL.md` and `references/` to CLI-primary / Workspace-secondary, add `agents/openai.yaml`.
- [x] 4. **Update `skills/genie-agent-optimization-loop` & normalize `skills/genie-deep-research`** — align runtime priority, terminology, headless CLI behavior, and `agents/openai.yaml` across all three skills.
- [ ] 5. **[Deferred] Update `mcp/mcp-genie-agent-versioning`** — update docs/instructions for Genie Code CLI primary + Workspace secondary, make auth/tool error text runtime-agnostic, and (if approved) implement + test local `stdio` transport mode.
- [x] 6. **Align `ideas/README.md`** (focused scope: `ideas/README.md` only).
- [x] 7. **Evolve `skills/genie-deep-research` -> `skills/databricks-architecture-plan`** — rename directory, author specialized `SKILL.md`, `references/architecture-planning-playbook.md`, updated `references/research-surfaces.md`, deterministic `scripts/ref_arch_lookup.py` (with local tests), `agents/openai.yaml`, and update `README.md`.
- [x] 8. **Verify** — verify `scripts/ref_arch_lookup.py` tests, validate all internal Markdown links and YAML frontmatter across `skills/`, and review `git diff` (Section 2 `mcp-genie-agent-versioning` remains deferred; run its verification suite when Section 2 is resumed).
- [x] 9. **Enrich `skills/databricks-architecture-plan` with Databricks-authored skills & official docs implementation detail** — broadened Lane 2, updated `research-surfaces.md` and `architecture-planning-playbook.md` (Implementation Blueprint & Skill Handoff), bumped `SKILL.md` to `0.2.0`, added `links.json` cloud-specific `implementation_docs` resolution + tests in `ref_arch_lookup.py`, and verified.

---

## Open Decisions Before Implementing

1. **[Deferred] `mcp-genie-agent-versioning` transport:** Update docs/instructions only (connecting Genie Code CLI to the deployed Databricks App), or also add a **local `stdio` mode** so CLI users can run it locally with their Databricks CLI profile without deploying an App?
2. **[Resolved] In-repo skill discovery:** Kept skills canonically under [`skills/`](./skills/) with copy/symlink install instructions in [`README.md`](./README.md); no `.agents/skills/` symlinks in this repository.
3. **[Resolved] `ideas/` folder:** Updated [`ideas/README.md`](./ideas/README.md) only to reflect Genie Code CLI primary / Workspace Genie Code secondary; individual `ideas/0*.md` docs left untouched for now.
4. **[Resolved] `databricks-architecture-plan` specialization:** Rename and specialize `skills/genie-deep-research/` into `skills/databricks-architecture-plan/` focused on Databricks project & architecture planning (Option A), bundle a deterministic `scripts/ref_arch_lookup.py` helper for **Genie Code CLI** (with MCP / **Workspace Genie Code** fallback), and automatically select the closest industry match from the 70 Reference Architecture boards.
