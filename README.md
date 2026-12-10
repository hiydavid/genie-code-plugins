# genie-code-plugins

Plugins, MCP servers, and agent skills for [Databricks Genie Code](https://docs.databricks.com/aws/en/genie-code/).

This repository targets **Genie Code CLI** as the primary runtime and **Workspace Genie Code** as the secondary runtime.

## Runtime Compatibility Matrix

| Plugin | Type | Genie Code CLI (Primary) | Workspace Genie Code (Secondary) |
| --- | --- | --- | --- |
| [`mcp-genie-agent-versioning`](./mcp/mcp-genie-agent-versioning/) | MCP server | Connects to the deployed Databricks App endpoint (`https://<app-url>/mcp`) via `genie mcp add` or `~/.genie/config.toml` (CLI-first setup docs and optional local `stdio` transport are pending). | Supported via **Genie Code settings -> MCP Servers -> Custom MCP server** against the deployed Databricks App (OBO auth + CORS preflight). |
| [`genie-ontology-readiness`](./skills/genie-ontology-readiness/) | Agent skill | Supported. Uses built-in `~/.genie/skills/.system/` Databricks skills, explicit `--profile`, warehouse SQL, Genie One MCP, and `databricks genie ask` (v1.9.0+); prints the Readiness Card cleanly to terminal or headless stdout. | Supported. Uses native workspace tools, Catalog Explorer, read-only SQL, Genie One MCP or UI fallback, and native Page drafting. |
| [`genie-agent-optimization-loop`](./skills/genie-agent-optimization-loop/) | Agent skill | Supported. Runs via `/goal`, interactive sessions, or headless `genie exec` (resuming by `run_id`); uses built-in `databricks-core` and `databricks-genie-agents`, explicit `--profile`, local Python hashing/diffing, and optional `mcp-genie-agent-versioning`. | Supported. Uses native workspace tools and invoking user permissions (no terminal or CLI assumed); supports `/goal` when available. |
| [`legacy-agent-to-genie-migration`](./skills/legacy-agent-to-genie-migration/) | Agent skill | Supported. Uses built-in Databricks skills, explicit `--profile`, stable configuration projection and envelope hashing, conditionally loaded KA or SA migration guidance, approval-gated revisions, parity validation, and controlled cutover. | Supported. Uses native workspace revisions or deterministic read-back when available and stops before mutation when drift cannot be verified; never assumes a terminal, local filesystem, local Python runtime, or `databricks` CLI. |
| [`databricks-architecture-plan`](./skills/databricks-architecture-plan/) | Agent skill | Supported. Runs 4 parallel read-only planning lanes across Databricks Reference Architecture Explorer (`arch-explorer` MCP or bundled `scripts/ref_arch_lookup.py`), platform maturity/region data, live workspace/Unity Catalog via explicit `--profile` and built-in `~/.genie/skills/.system/` skills, and local repo conventions with clean terminal or headless stdout. | Supported. Runs read-only planning lanes using native workspace tools, Unity Catalog metadata/SQL, and configured MCP servers such as `arch-explorer` or Genie One MCP (no local terminal, Python runtime, or `databricks` CLI assumed; unavailable Reference Architecture lookups are recorded cleanly in **Unresolved**). |
| [`genie-trace-analytics-eval`](./skills/genie-trace-analytics-eval/) | Agent skill | Supported. Uses bounded Unity Gateway OTEL queries, explicit `--profile`, deterministic local session/cohort helpers, and approval-gated precomputed MLflow evaluation without replaying Genie requests. | Supported. Uses native bounded SQL and MLflow/notebook workflows under the invoking user's permissions; no terminal, local Python runtime, or `databricks` CLI is assumed. |

## MCP Servers

| Plugin | Description |
| --- | --- |
| [`mcp-genie-agent-versioning`](./mcp/mcp-genie-agent-versioning/) | Prompt-routed Genie Agent configuration version store deployed as a Databricks App. Provides save, list, diff, get, and restore tools for Genie Agent configurations with OBO auth and Unity Catalog persistence. |

## Agent Skills

| Skill | Description |
| --- | --- |
| [`genie-ontology-readiness`](./skills/genie-ontology-readiness/) | Evidence-backed, six-layer readiness assessment and guided remediation workflow for launching one business domain with Genie Ontology. |
| [`genie-agent-optimization-loop`](./skills/genie-agent-optimization-loop/) | Bounded `/goal` workflow with UC-backed snapshots, benchmark QC, iterative Genie Agent tuning, safe rollback, and final audit. |
| [`legacy-agent-to-genie-migration`](./skills/legacy-agent-to-genie-migration/) | Approval-gated migration, parity validation, and cutover of one legacy Knowledge Assistant or Supervisor Agent to one replacement Genie Agent root. |
| [`databricks-architecture-plan`](./skills/databricks-architecture-plan/) | Strictly read-only Databricks project and architecture planning skill that triangulates official Reference Architecture blueprints, cloud/region maturity, live Unity Catalog reality (reuse vs. net-new), and local repository conventions into a grounded architecture plan. |
| [`genie-trace-analytics-eval`](./skills/genie-trace-analytics-eval/) | Bounded Genie One and Genie Code unified-trace analytics, deterministic multi-turn cohort extraction, and approval-gated precomputed MLflow evaluation. |

## Installation & Setup

### Agent Skills

Skills in this repository live canonically under [`skills/`](./skills/) and are designed to complement the built-in Databricks system skills installed in `~/.genie/skills/.system/` (such as `databricks-core`, `databricks-data-discovery`, `databricks-genie-agents`, `databricks-metric-views`, `databricks-unity-catalog`, and `databricks-unity-gateway`).

#### Primary — Genie Code CLI

Install a skill for personal use under `~/.genie/skills/<skill>/`, or share it with your team in a target repository under `.agents/skills/<skill>/`.

Copy or symlink directly from a local clone of this repository:

```bash
# Personal install (all Genie Code CLI sessions)
mkdir -p ~/.genie/skills
cp -R /path/to/genie-code-plugins/skills/<skill> ~/.genie/skills/<skill>
# Or symlink to stay synced with your local checkout:
ln -s /path/to/genie-code-plugins/skills/<skill> ~/.genie/skills/<skill>

# Team / repo-shared install (inside your target project repo)
mkdir -p .agents/skills
cp -R /path/to/genie-code-plugins/skills/<skill> .agents/skills/<skill>
```

#### Secondary — Workspace Genie Code

Copy the desired skill directory from `skills/<skill>/` into your Databricks workspace:

- **Workspace-wide:** `Workspace/.assistant/skills/<skill>/`
- **Personal user skill:** `/Users/{username}/.assistant/skills/<skill>/`

### MCP Servers

#### Primary — Genie Code CLI

Deploy the MCP server (for example, `mcp-genie-agent-versioning` as a Databricks App per [`mcp/mcp-genie-agent-versioning/README.md`](./mcp/mcp-genie-agent-versioning/README.md)), then register its `/mcp` endpoint with Genie Code CLI using `genie mcp add` (confirm flags with `genie mcp add --help`) or by adding an entry to `~/.genie/config.toml`:

```bash
genie mcp add genie-agent-versioning --url https://<app-url>/mcp
```

Or configure the server in `~/.genie/config.toml` under `[mcp_servers.<name>]` following the Genie Code CLI MCP configuration reference.

#### Secondary — Workspace Genie Code

In the Databricks workspace UI:

1. Open **Genie Code settings -> MCP Servers**.
2. Click **Add Server** and choose **Custom MCP server**.
3. Select the deployed Databricks App and click **Save**.

### Persistent Instructions

#### Primary — Genie Code CLI

Genie Code CLI loads persistent instructions from:

- **Repository-level:** `AGENTS.md` at the repository root (see this repository's [`AGENTS.md`](./AGENTS.md)).
- **Personal:** `~/.genie/AGENTS.md`.

Place cross-session workflow rules (such as calling `save_agent_config_version` before editing a Genie Agent) in `AGENTS.md` or `~/.genie/AGENTS.md`.

#### Secondary — Workspace Genie Code

Workspace Genie Code loads persistent instructions from:

- **Personal user instructions:** `/Users/{username}/.assistant_instructions.md`
- **Workspace-wide instructions:** `/Workspace/.assistant_workspace_instructions.md`

## Ideas

See [`ideas/`](./ideas/) for proposed plugins and extensions under exploration.

## Development

See [`AGENTS.md`](./AGENTS.md) for the contributor and coding-agent contract, runtime conventions, and verification commands.

MCP plugin directories under `mcp/` are self-contained with their own `pyproject.toml`, requirements, and tests. Agent skill directories under `skills/` follow the standard `SKILL.md` layout with focused `references/` and `agents/openai.yaml` metadata.
