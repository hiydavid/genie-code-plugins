# 2. Genie Agent Build (`genie-agent-build`)

**Plugin:** `genie-agent-build` — `Genie Code CLI` skill with deterministic stdlib Python compiler (`Workspace Genie Code` fallback)  
**Status:** Designed (narrowed and renamed from former Idea 4 "Agent Build, Migration & Portability" to distinguish from shipped [`legacy-agent-to-genie-migration`](../skills/legacy-agent-to-genie-migration/))

---

## Problem & scope

DABs supports Genie Spaces as code (`resources.genie_spaces` + `databricks bundle generate genie-space`), and [`legacy-agent-to-genie-migration`](../skills/legacy-agent-to-genie-migration/) already handles migrating legacy Knowledge Assistants and Supervisor Agents into Genie Agents. What remains painful—and completely uncovered by built-in `databricks-dabs` (zero Genie docs) and `databricks-genie-agents` (uses naive whole-file `.replace()`)—is **building a valid, environment-specific `.geniespace.json` (`serialized_space`) payload from a reviewable source template across `dev` / `staging` / `prod`**.

This is a **deterministic compiler/linter problem**, not an API or MCP problem.

### When this skill is needed vs. native DABs

- **Greenfield / small Agents:** Databricks CLI (`v1.30.0+`) allows `resources.genie_spaces.serialized_space` to be written as **inline YAML** (where `${var.*}` DABs substitutions work directly), and CLI `v1.30.0` also introduces Private Preview `resources.genie_agents` with a typed YAML `definition`. For small greenfield Agents, inline YAML may already suffice.
- **Brownfield / UI-authored Agents (the primary target here):** `databricks bundle generate genie-space` exports a concrete `*.geniespace.json` referenced via `file_path`. DABs substitutions do **not** apply inside external JSON files, and `resources.genie_spaces` has no `dataset_catalog` / `dataset_schema` fields (unlike `resources.dashboards`). Re-running `bundle generate genie-space` also overwrites placeholders with concrete source-environment identifiers.

---

## Runtime contract (`AGENTS.md`)

- **Primary runtime (`Genie Code CLI`):**
  - Executes the bundled, dependency-free Python script (`scripts/genie_agent_build.py`, Python stdlib only) locally against the user's bundle repo.
  - Builds on built-in `databricks-core`, `databricks-dabs`, and `databricks-genie-agents`, passing `--profile <profile>` explicitly on all `databricks bundle` commands.
  - Keeps raw `serialized_space` JSON out of model context: the script prints a compact identifier, placeholder, warning, and diff report cleanly to stdout (safe for interactive sessions and headless `genie exec`).
- **Secondary runtime (`Workspace Genie Code`):**
  - Never assumes a local terminal, local Python runtime, or `databricks` CLI.
  - Provides a clean fallback: explains the exact `serialized_space` v2 schema invariants, sort order rules, and `databricks.yml` / `resources.genie_spaces` layout (including inline YAML `${var.*}` when applicable), and gives copy-pasteable `genie_agent_build.py` + `databricks bundle` commands for local/CI execution without letting the LLM hand-edit large JSON payloads.

---

## What the platform already covers

| Capability | Native coverage | Source |
| --- | --- | --- |
| Define Agent as code | `resources.genie_spaces` (`title`, `description`, `warehouse_id`, `serialized_space` inline YAML/JSON or `file_path`, `parent_path`, `permissions`, `lifecycle`, `etag`; direct deployment engine, CLI ≥ 1.3.0). | [DABs resources](https://docs.databricks.com/aws/en/dev-tools/bundles/resources) |
| Live → DABs export | `databricks bundle generate genie-space --existing-id <id>` emits resource YAML + `*.geniespace.json`. | [Bundle commands](https://docs.databricks.com/aws/en/dev-tools/cli/bundle-commands) |
| Live → file sync | `databricks bundle generate genie-space --resource <key> --watch --force` polls UI edits back into the file. | [Bundle commands](https://docs.databricks.com/aws/en/dev-tools/cli/bundle-commands) |
| Bind / preview / deploy | `databricks bundle deployment bind`, `bundle plan`, `bundle deploy` (with `--profile <profile>`). | [Bundle commands](https://docs.databricks.com/aws/en/dev-tools/cli/bundle-commands) |
| Live config versioning & diff | [`mcp-genie-agent-versioning`](../mcp/mcp-genie-agent-versioning/) snapshots, diffs, and restores live Agent configs in UC. | This repository |

---

## Why naive find-and-replace fails

References hide across structured fields, volume paths, SQL text, and prose inside `serialized_space`:

| Location in `serialized_space` | Form |
| --- | --- |
| `data_sources.tables[].identifier` | Structured three-part identifier |
| `data_sources.metric_views[].identifier` | Structured three-part identifier |
| `data_sources.volumes[].path` | Structured `/Volumes/<catalog>/<schema>/<volume>` path |
| `instructions.sql_functions[].identifier` | Structured three-part identifier |
| `instructions.join_specs[].left/right.identifier` | Structured three-part identifier |
| `instructions.example_question_sqls[].sql` | SQL text |
| `instructions.sql_snippets.{filters,expressions,measures}[].sql` | SQL text |
| `benchmarks.questions[].answer[].content` | SQL text (may be `[]` for Agent-mode benchmarks) |
| `text_instructions[].content`, table/metric-view `description` | Prose |

Three traps break naive `.replace()` or marker-only prebuilds (such as the reference script in `databricks-solutions/databricks-blogposts/2026-08-genie-agent-cicd`):

1. **Sort invariants:** The API rejects unsorted input—`tables` and `metric_views` must be sorted by `identifier`, `column_configs` by `column_name`, `sql_functions` by `(id, identifier)`, and ID-keyed arrays by `id`. Remapping catalog prefixes can change lexicographic order and silently invalidate the payload unless re-sorted.
2. **Strict v2 validation rules:** `version: 2`, 32-char lowercase-hex IDs, namespace uniqueness, array-valued text fields, two-element join-spec `sql` with relationship annotation, and current platform caps (**≤ 50 data sources** across tables/views/metric views, **≤ 10 managed UC volumes**, **≤ 10 MCP connectors**, **≤ 1 `text_instructions` item**, ≤ 25,000 chars per string, ≤ 3.5 MB total).
3. **Silent artifact staleness:** A target-name marker cannot prove a built file matches the current source template and mapping spec; freshness requires deterministic rebuild + byte-for-byte comparison.

---

## v1 design

### Two source modes converging on one template

1. **Template mode (Git-first):** Committed source `src/genie/templates/<agent>.geniespace.json` contains explicit named placeholders (`${analytics_catalog}`, `${sales_schema}`). `render` substitutes declared values, repairs sort order, validates v2 rules, and emits `build/genie/<target>/<agent>.geniespace.json`.
2. **Imported mode (brownfield / UI re-sync):** `templatize` converts a concrete `bundle generate genie-space` export into a target-neutral template using conservative rules (exact structured identifiers, volume paths, and registered three-part SQL tokens; stop and flag ambiguity rather than guessing).

### Dependency-free build spec (`genie-agent-build.json`)

JSON (zero PyYAML dependency) declaring per-target named `values` plus optional brownfield escape hatches (`table_map` > `schema_map` > `catalog_map` precedence). Never parses `databricks.yml` with regular expressions; `warehouse_id`, title, description, permissions, and workspace paths stay in DABs YAML.

```json
{
  "source_target": "dev",
  "targets": {
    "dev": {
      "values": {
        "analytics_catalog": "dev_analytics",
        "sales_schema": "scratch"
      }
    },
    "staging": {
      "values": {
        "analytics_catalog": "stg_analytics",
        "sales_schema": "staging"
      },
      "table_map": {
        "dev_analytics.crm.orders": "stg_analytics.crm.orders"
      }
    },
    "prod": {
      "values": {
        "analytics_catalog": "prod_analytics",
        "sales_schema": "sales"
      }
    }
  }
}
```

### Multi-target DABs layout

```yaml
# databricks.yml
sync:
  include:
    - build/genie/**

# resources/sales.genie_space.yml
resources:
  genie_spaces:
    sales:
      warehouse_id: ${var.warehouse_id}
      file_path: ../build/genie/${bundle.target}/sales.geniespace.json
```

Generated target files under `build/genie/` are **gitignored by default** (with an optional committed lockfile mode where `check` enforces exact byte-for-byte equality).

### CLI subcommands (`scripts/genie_agent_build.py`)

| Command | Purpose |
| --- | --- |
| `templatize --source-target <t> --input <export> --output <template>` | Convert a concrete export into a target-neutral template; fail closed on ambiguity |
| `render --target <t>` | Emit a substituted, re-sorted, validated target `.geniespace.json` + compact change report |
| `check --target <t>` | Recompute expected output and byte-compare against the built artifact |
| `validate <file>` | Validate `serialized_space` v2 schema, sort order, IDs, and current caps with JSON-path errors |
| `report <file>` | Summarize data sources, volumes, placeholders, warnings, and mapping coverage without printing raw JSON |

### End-to-end promotion flow (`Genie Code CLI`)

```text
1. EXPORT (native)      databricks bundle generate genie-space --existing-id <dev-id> --key sales --profile <dev>
2. TEMPLATIZE (import)  python3 scripts/genie_agent_build.py templatize --source-target dev --input <export> --output src/genie/templates/sales.geniespace.json
3. RENDER               python3 scripts/genie_agent_build.py render --target staging
4. CHECK                python3 scripts/genie_agent_build.py check --target staging
5. REVIEW               inspect compact report only; never dump raw serialized_space into context
6. VALIDATE (native)    databricks bundle validate --strict --target staging --profile <staging>
7. PLAN (native)        databricks bundle plan --target staging --profile <staging>
8. DEPLOY (native)      databricks bundle deploy --target staging --profile <staging>
9. BIND (first time)    databricks bundle deployment bind sales <staging-space-id> --target staging --profile <staging>
```

> Prerequisite: Referenced tables, metric views, SQL functions, and UC volumes must already exist in the target environment before first Agent deployment. Terraform-engine bundles must run `databricks bundle deployment migrate` first because `resources.genie_spaces` requires the direct deployment engine.

---

## Packaging layout

```text
skills/genie-agent-build/
├── SKILL.md
├── agents/
│   └── openai.yaml
├── references/
│   ├── schema-invariants.md
│   └── dabs-promotion-flow.md
├── scripts/
│   └── genie_agent_build.py    # Python standard library only
└── tests/
    └── test_genie_agent_build.py
```

---

## Open watch items before building

1. **`resources.genie_agents` (Private Preview in CLI `v1.30.0`):** Track whether its typed YAML `definition` graduates to GA and supports native `${var.*}` substitutions end-to-end; if so, greenfield users may prefer it while `genie-agent-build` remains focused on brownfield `.geniespace.json` validation and re-sync.
2. **`bundle plan` diff fidelity:** Confirm whether `databricks bundle plan` diffs `serialized_space` cleanly for bound `genie_spaces` under the direct deployment engine.
3. **`--watch` staging file ergonomics:** Verify directing `bundle generate genie-space --watch` to a concrete staging file (never overwriting the canonical template) and decide whether a `pull` helper wrapper is needed after v1.
4. **Optional v2 workspace adoption audit:** Out of scope for v1; if ever needed, belongs as an API-backed tool in [`mcp-genie-agent-versioning`](../mcp/mcp-genie-agent-versioning/) rather than this local compiler skill.
