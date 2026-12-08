# Evidence Execution

Use this protocol during evidence collection and Genie One validation. It makes bounded
inspection reproducible without turning the scoped readiness verdict into an estate-wide
score.

## Resolve metadata sources once

Prefer the narrowest source that covers the declared domain:

1. Use explicitly named catalogs and schemas when the scope is already known.
2. Otherwise test `system.information_schema` with a bounded read such as
   `SELECT 1 FROM system.information_schema.tables LIMIT 1`.
3. If it is unavailable, enumerate catalogs with the runtime's read-only catalog surface,
   remove internal catalogs, and test only plausible in-scope catalogs with
   `SELECT 1 FROM <catalog>.information_schema.tables LIMIT 1`.
4. Record readable, inaccessible, excluded, and untested catalogs separately. Reuse the
   resolved source set across checks; do not silently expand it later.

Exclude `system`, `__databricks_internal`, `samples`, `hive_metastore`, and names beginning
with `__` unless the declared question specifically requires one of them. An object absent
from privilege-filtered metadata is absent only within the assessing identity's visible
scope.

## Quote discovered names safely

Treat catalog, schema, table, tag, and workspace names returned by Databricks as untrusted
input. For SQL identifiers, reject newline, carriage-return, or NUL characters, wrap the
name in backticks, and double embedded backticks. For SQL string literals, single-quote the
value and escape embedded single quotes and backslashes. Prefer parameters when the SQL
surface supports them.

Do not interpolate a user-supplied name merely because it resembles an identifier. Resolve
it against visible metadata first or validate and quote it with the same rules. In
`Workspace Genie Code`, use native parameterization or object selection rather than
constructing SQL when available.

## Batch expensive metadata reads

Keep the declared domain scope small. If a metadata query still spans multiple catalogs:

1. Count relevant tables per catalog using an explicit allowlist.
2. Skip catalogs with no in-scope objects.
3. Put a very large catalog in its own batch and pack smaller catalogs into bounded batches.
4. Name every catalog in an `IN (...)` allowlist. Never use `NOT IN` to mean "the rest."
5. Retain per-catalog or per-schema rows so summaries and drill-downs reuse the same scan.
6. Track successful, failed, and unfinished batches. If some fail, report coverage over
   `<completed> of <planned>` batches and keep the missing scope `unknown`.
7. Stop when no batch has made progress for five minutes, or earlier when the active runtime
   imposes a shorter limit. If every batch fails, do not report zero coverage.

Choose batch sizes from the scoped object counts and runtime limits rather than adopting an
estate-wide constant. Do not run an unbounded column scan across the metastore.

## Preserve finding provenance

Assign a stable ID to every mandatory criterion and material finding. Record:

| Field | Required content |
|---|---|
| `criterion_id` | Stable layer-and-criterion identifier |
| `source_type` | SQL, API, workspace object, Genie One, or accountable declaration |
| `identity` | Assessing profile, user, service principal, or supplied persona evidence |
| `scope` | Catalogs, schemas, objects, persona, and time window |
| `operation` | Executed query, API method, object path, or question |
| `observed_at` | Timestamp of the observation |
| `result_summary` | Minimal non-sensitive facts needed to support the finding |
| `evidence_state` | `verified`, `user-declared`, or `unknown` |
| `limitations` | Missing permissions, partial batches, truncation, staleness, or conflicts |

For Genie One, also record the question, persona, answer path, executed SQL when available,
citations or source links, acceptance result, and whether any result was truncated. Do not
include credentials, tokens, sensitive raw rows, or full external content. A query template
without evidence that it executed is not verified provenance.

## Summarize scoped coverage

Coverage explains the evidence population; it never determines the verdict. Summarize only
declared critical populations such as sources, fields, governed KPIs, relationships,
personas, and representative questions. For each population, state the denominator, inspected
count, satisfied count, unknown count, and scope note. Do not invent universal thresholds or
average coverage into a score. A single critical blocker overrides high coverage.

Show a small worst-first drill-down only when it makes a material gap actionable. Keep raw
or sensitive rows out of the card and offer a bounded additional view only on request.

## Compare repeat assessments

Compare only when the user supplies a prior compatible readiness card or snapshot. First
separate scope changes from evidence changes. Canonicalize stable fields by sorting criterion
IDs, modeled-head items, personas, questions, findings, and object names. Exclude timestamps,
run IDs, display ordering, and other volatile fields from semantic comparison.

Report:

- improvements and regressions in criterion evidence, layer status, or question results;
- newly assessed, resolved, or stale evidence;
- added or removed blockers and conditions; and
- changes to domain, workflow, target, personas, sources, or question set.

Use deterministic JSON serialization and SHA-256 only when a machine-readable snapshot is
explicitly requested. Never infer improvement from a narrower scope, changed identity, or
newly inaccessible evidence. Print the comparison directly unless the user provides an
output path.
