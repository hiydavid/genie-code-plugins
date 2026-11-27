# genie-code-plugins

Plugins and extensions for [Databricks Genie Code](https://docs.databricks.com/aws/en/genie-code/).

## MCP Servers

| Plugin | Description |
| --- | --- |
| [`mcp-genie-agent-versioning`](./mcp/mcp-genie-agent-versioning/) | Prompt-routed Genie Agent configuration version store on Databricks Apps. Provides save, list, get, and restore tools for Genie Agent configurations with OBO auth and Unity Catalog persistence. |

## Agent Skills

| Skill | Description |
| --- | --- |
| [`genie-ontology-readiness`](./skills/genie-ontology-readiness/) | Evidence-backed, six-layer readiness assessment and guided remediation workflow for launching one business domain with Genie Ontology. |
| [`genie-agent-optimization-loop`](./skills/genie-agent-optimization-loop/) | Bounded `/goal` workflow with UC-backed snapshots, benchmark QC, iterative Genie Agent tuning, safe rollback, and final audit. |
| [`genie-deep-research`](./skills/genie-deep-research/) | Multi-angle, read-only deep research across public sources, local codebases, and Databricks assets with primary-source verification and terminal/headless synthesis. |

Install a workspace skill by copying its folder to
`Workspace/.assistant/skills/` (or `/Users/{username}/.assistant/skills/` for user skills).
For Genie Code CLI, copy the skill folder to `~/.genie/skills/` (personal) or
`.agents/skills/` in your repository (shared with your team).

## Ideas

See [`ideas/`](./ideas/) for proposed plugins and extensions under exploration.

## Development

MCP plugin directories are self-contained with their own `pyproject.toml`, requirements,
and tests. Agent skill directories follow the standard `SKILL.md` layout and can include
focused references or executable helpers when needed.
