# Trade-Off Rubric & Output Template

Single source of truth for Steps 3–4 (Databricks design evaluation and final report
synthesis).

## 1. Five-Area Databricks Design Trade-Off Rubric

Explicitly evaluate all five areas and justify the recommended choice against alternatives:

| Decision Area | Options to Compare | Default Stance & Key Trade-Off Triggers |
|---|---|---|
| **1. Ingestion & External Access** | **Lakeflow Connect** vs. **Auto Loader** (`cloudFiles`) vs. **Lakehouse Federation** vs. **Streaming** (Kafka / Event Hubs / Kinesis / Zerobus) / **Delta Sharing** | Default to **Lakeflow Connect** for supported SaaS/ERP/RDBMS (verify CDC limits/prereqs in docs/skills) and **Auto Loader** for cloud file landing. Use **Lakehouse Federation** for low-volume zero-copy or phased migration (watch source DB load), streaming/Zerobus for low-latency events, and **Delta Sharing** for cross-org/platform sharing. |
| **2. Transformation & Orchestration** | **Lakeflow Spark Declarative Pipelines** vs. **Lakeflow Jobs** | Default to **Lakeflow Spark Declarative Pipelines** for declarative Bronze -> Silver -> Gold materializations, streaming/incremental updates, and data quality expectations. Use **Lakeflow Jobs** for custom scripts, ML training/inference, Python wheels, or multi-step orchestration (hybrid Jobs orchestrating Declarative Pipelines is common). |
| **3. Compute Model** | **Serverless** (SQL, Jobs, Pipelines) vs. **Classic** | Default to **Serverless** for fast startup, autoscaling, and low ops overhead—subject to region availability, network egress/compliance rules, and runtime support. Choose **Classic** only when custom VPC/init scripts, specialized GPUs, custom instance profiles, or unsupported Spark configs are mandatory. |
| **4. Unity Catalog Governance & Semantics** | 3-level namespace, env isolation, **Managed vs. External** tables, Liquid Clustering & Predictive Optimization, ABAC/row filters/masks, **Metric Views** & certification | Default to **UC Managed Delta tables** with **Liquid Clustering** and **Predictive Optimization** (External only if another engine owns writes). Isolate `dev`/`stage`/`prod` via catalogs (or workspaces for compliance). Enforce row filters, column masks, and governed tags; model canonical KPIs in **Metric Views** and certify Gold assets. |
| **5. Consumption, BI, AI & Apps** | **AI/BI Dashboards + Metric Views** vs. **Genie Spaces / Genie One** vs. **Mosaic AI** (Model Serving, Vector Search, Agent Framework, MLflow) vs. **Databricks Apps** | Use **Metric Views + AI/BI** for governed KPIs; add **Genie** once semantics are governed (recommend `genie-ontology-readiness` before piloting Genie Ontology). Use **Mosaic AI** for custom ML, RAG/Vector Search, and evaluated agents; use **Databricks Apps** with OBO auth for interactive operational/AI web UIs. |

## 2. Output Delivery Rules

- Use **Simplified Technical English** with concise Markdown tables and a Mermaid diagram.
- **Interactive `Genie Code CLI` / `Workspace Genie Code`:** Print the complete plan
  directly to the terminal (or chat).
- **Headless (`genie exec`, `--json`, `--output-schema`):** Emit clean stdout conforming
  strictly to the requested schema with no conversational filler and **no unsolicited files**.
- **Explicit file output only:** Write a `.md` file only when the user explicitly requests
  one or gives an output path, then return a brief pointer and key takeaways.

## 3. Report Template

````markdown
# Databricks Architecture Plan: <Project / Workload Name>

**Runtime:** <Genie Code CLI | Workspace Genie Code | Other CLI>
**Target Cloud & Region:** <AWS | Azure | GCP> — `<region>`
**Reference Architecture Board(s):** `<industry_id>` ([Interactive Viewer](https://databricks-industry-solutions.github.io/databricks-reference-architecture/app/index.html?industry=<id>&cloud=<cloud>))
**Close Alternatives Considered:** `<alt_id_1>`, `<alt_id_2>` (or "None")

## Top-line recommendation
<2–4 sentences: recommended pattern, compute/governance stance, highest-leverage reuse, and top risk/decision gate.>

## Target architecture
```mermaid
flowchart LR
  SRC["Sources"] --> ING["Ingestion (Lakeflow Connect / Auto Loader)"]
  ING --> BRZ["Bronze (UC Managed)"]
  BRZ --> SLV["Silver (Lakeflow Declarative Pipelines)"]
  SLV --> GLD["Gold & Metric Views"]
  GLD --> BI["AI/BI & Genie"]
  GLD --> AI["Mosaic AI / Databricks Apps"]
```

- **Reference Architecture Viewer:** [<Industry Name> on <Cloud>](https://databricks-industry-solutions.github.io/databricks-reference-architecture/app/index.html?industry=<id>&cloud=<cloud>)
- **Blueprint adaptations:** <Kept vs. tailored vs. intentionally omitted.>
- **Close alternative boards:** <Why the primary board(s) beat runner-ups.>

## Reuse vs. net-new matrix
| Layer / Capability | Existing Asset (`catalog.schema.object` or repo path) | Disposition | Evidence & Rationale |
|---|---|---|---|
| Ingestion / Sources | `<asset or None>` | `Reuse as-is` \| `Extend / govern` \| `Replace / deprecate` \| `Net-new` \| `Unknown` | `<SQL/CLI/file:line or access note>` |
| Medallion / Pipelines | ... | ... | ... |
| Governance / Semantics | ... | ... | ... |
| Serving / BI / AI / Apps | ... | ... | ... |
| Delivery / CI/CD (DABs/IaC) | ... | ... | ... |

## Key Databricks design decisions & trade-offs
| Decision Area | Recommended Choice | Alternatives Considered | Rationale, Trade-offs & Revisit Trigger |
|---|---|---|---|
| Ingestion & External Access | ... | ... | ... |
| Transformation & Orchestration | ... | ... | ... |
| Compute Model | ... | ... | ... |
| Unity Catalog Governance & Semantics | ... | ... | ... |
| Consumption, BI, AI & Apps | ... | ... | ... |

## Cloud, region, maturity & compliance flags
| Capability / Service | Cloud & Region (`<cloud>` / `<region>`) | Maturity | Compliance, Security & Fallback Notes |
|---|---|---|---|
| `<Service or connector>` | `Available` \| `Limited` \| `Unavailable` \| `Unverified` | `GA` \| `Public Preview` \| `Beta` | `<CSP/PrivateLink/CMK note + GA fallback if preview>` |

## Solution Accelerators & phased implementation roadmap
### Relevant Databricks Solution Accelerators
- **<Accelerator Name>** ([link](<url>)) — <Value and adaptations; or "None matched in inspected scope".>

### Phased Roadmap
1. **Phase 0 — Foundation & Governance:** <UC namespace/grants, DABs/IaC, network/compliance sign-off, gate.>
2. **Phase 1 — MVP Vertical Slice:** <Core ingestion, Bronze/Silver/Gold, initial Metric Views/BI or Genie pilot, acceptance criteria.>
3. **Phase 2 — Scale, AI & Operationalization:** <Additional sources, Mosaic AI/Genie/Apps, cost/SLA hardening, follow-on skills.>

#### Implementation Blueprint & Skill Handoff
| Component / Phase | Verified Implementation Detail & Prerequisite (doc or skill citation) | Recommended Execution Skill |
|---|---|---|
| `<Phase 0 / DABs & UC Foundation>` | `<UC grants, DABs schema, SP/OBO auth, or Serverless prereq — cited>` | `<e.g., databricks-unity-catalog / databricks-asset-bundles>` |
| `<Phase 1 / Ingestion & Pipelines>` | `<Connector/Zerobus CDC limit, Auto Loader or Declarative Pipeline constraint — cited>` | `<e.g., databricks-lakeflow-pipelines / databricks-core>` |
| `<Phase 2 / Semantics, Genie, AI & Apps>` | `<Metric View YAML/grant, Genie Space, Mosaic AI, or Apps OBO auth prereq — cited>` | `<e.g., databricks-metric-views / genie-ontology-readiness / databricks-genie-agents / databricks-apps>` |

## Scope searched
- **Reference Architecture Explorer:** `<arch-explorer MCP | scripts/ref_arch_lookup.py | Skipped (reason)>`, boards `<id(s)>`, `<cloud>` / `<region>`.
- **Databricks-authored skills inspected:** `<~/.genie/skills/.system/... & ~/.databricks/aitools/skills/... paths, Skills MCP, or workspace/Unity Gateway skills — or None (reason)>`.
- **Official Databricks documentation:** `<Docs MCP queries, implementation_docs / docs.databricks.com URLs, release notes — or Skipped (reason)>`.
- **Live Databricks workspace:** Profile `<profile or N/A>`, catalogs/schemas `<list>`, `system.*` window `<window or N/A>`, Genie One `<MCP | CLI | UI | N/A>`.
- **Local repository:** `<paths/manifests/Git ref or None>`.

## Unresolved
- **<Gap / Blocker / Conflict>:** <What could not be verified (unavailable MCP, CSP block, missing UC grants, MCP `401`, conflicting docs/skills, unconfirmed SLA), impact, and owner/next step.>
````
