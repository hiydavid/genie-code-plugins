# KASA Migration Protocol

Use this protocol for one legacy Knowledge Assistant (KA) or Supervisor Agent (SA). The
replacement is one Genie Agent root with supported existing sub-agents when appropriate.
The protocol separates inspection, construction,
validation, and cutover so creation approval cannot silently expand into destructive
retirement.

## Phase 1: Establish the migration contract

Record:

- Databricks workspace and explicit `Genie Code CLI` profile
- Legacy type and immutable ID
- Saved legacy configuration version or canonical SHA-256
- Required capabilities, users, permission personas, and acceptance questions
- Known human, API, app, job, notebook, and workflow callers
- Target title, workspace path, warehouse, owner, and expected operating mode
- Target strategy: native KA migration or controlled rebuild
- For an SA, whether existing Genie Agents can remain separate as sub-agents and whether
  every known caller can use Agent mode
- Whether source preparation is allowed; default is no

Caller discovery is best effort. Inspect accessible endpoint metadata, permissions, audit
evidence, repo references, jobs, apps, and configuration, but do not claim completeness.
Ask the user to confirm the caller list before caller cutover.

## Phase 2: Inspect read-only

Load `databricks-core` and `databricks-genie-agents`. In `Genie Code CLI`, confirm the
profile and pass `--profile <profile>` on every Databricks command. Use the current legacy
commands documented by `databricks-genie-agents`; check `--help` rather than guessing a
flag when the installed CLI differs. Load `databricks-unity-catalog` for volume or grant
work and `databricks-unity-gateway` for MCP service work. If installed skill guidance
conflicts with current official documentation or the live API schema, use
`databricks-docs`, record the inspected versions, and resolve the conflict before design.

For either legacy type, capture only the metadata needed for migration:

- identity, description, instructions, status, endpoint, and owner
- permissions and intended personas
- examples and their evaluation guidance
- source/tool identities, descriptions, and configurations
- accessible dependency status and grants
- known callers and current request/response contract

For a KA, inspect every knowledge source and distinguish:

- managed Unity Catalog volume or volume directory
- Vector Search index
- Unity Catalog table with a file column
- unavailable, empty, or inaccessible source

For an SA, inspect every tool recursively enough to classify it, but do not mutate or
query sensitive content. Capture tool type, immutable target, routing description,
required permission, and whether it is essential. Inspect linked KAs and Genie spaces as
dependencies; do not migrate them as separate resources under this workflow.

Create a stable legacy configuration projection rather than hashing the raw API response:

- include user-authored name/description/instructions, source or tool type and immutable
  target, source/tool descriptions, examples/guidelines, and other saved behavior
- exclude runtime state, timestamps, creator, provisioning IDs, endpoint health,
  experiment IDs, knowledge-cutoff timestamps, and other server-generated output
- sort unordered collections by immutable ID or normalized semantic key while preserving
  order only where order changes behavior
- record permissions, endpoint/caller state, and dependency health in a separately
  timestamped inventory; do not put volatile inventory into the configuration hash

In `Genie Code CLI`, serialize the projection with sorted JSON keys and compact separators
and compute SHA-256 locally. Never print secrets or the complete raw configuration. Retain
only a temporary local copy outside the repository unless the user requests an artifact
path. In `Workspace Genie Code`, use a saved configuration revision, deterministic
workspace-native export, or bounded field-by-field snapshot of the saved editor
configuration immediately before mutation. If none supports deterministic comparison,
record drift verification as unknown and stop before mutation.

## Phase 3: Build the plan

Use [capability-map.md](capability-map.md) and current official Databricks guidance to
classify every capability:

- `direct`: target behavior has a supported replacement-root representation
- `conditional`: a supported representation exists only after named prerequisites,
  permission work, limit checks, or live validation
- `external-retention`: a non-behavioral artifact stays outside the target and must be
  retained and verified before legacy retirement
- `gap`: one Genie Agent root cannot preserve the required behavior

The plan must include:

1. Legacy inventory and evidence scope
2. Per-capability classification and rationale
3. Target sources, structured context, and minimal global instructions
4. Current limit checks for source counts, payload size, MCP connections, and document
   indexing
5. Permission matrix by persona
6. Fixed validation corpus and acceptance criteria
7. Known-caller cutover matrix
8. Rollback path and retirement prerequisites
9. External-retention artifacts, owners, locations, access checks, and retention evidence

Do not proceed if required behavior is a `gap`. Optional behavior may be excluded only when
the user explicitly accepts that scope reduction before target creation. An
`external-retention` item does not block creation, but it remains a retirement blocker
until verified or explicitly waived.

### KA target design

- Check the current native KA migration eligibility and document what it migrates, omits,
  chooses automatically, and does to the legacy editing state. Recommend it when its
  placement and generated target meet the contract; otherwise state why the controlled
  rebuild is preferable.
- Map eligible managed volumes to `data_sources.volumes`.
- Turn source-specific purpose and routing into volume descriptions.
- Synthesize at most one short global instruction for behavior that cannot be represented
  in structured source context.
- Preserve name and description when useful, but make the target identity unambiguous.
- Do not copy legacy examples into target context by default.

When a KA source points to a directory, Genie Agent indexing covers the entire volume.
Verify that unrelated or sensitive documents would not enter scope. Otherwise block and
propose separately approved preparation of a dedicated managed volume.

### SA target design

Start from the legacy domain boundaries. Use existing Genie Agents as sub-agents when their
independent configuration, ownership, permissions, or validation boundary should remain.
Merge only capabilities that form one coherent root domain and remain within current
limits:

- attach eligible existing Genie Agents as sub-agents after verifying current preview,
  Agent-mode-only behavior, source/nesting/run limits, cycle rules, permissions, and caller
  compatibility
- merge eligible Genie sources only when flattening does not duplicate tables, Metric
  Views, governed logic, or domain instructions
- map linked KAs through their eligible managed volumes
- map direct volume tools to volume sources
- map supported MCP capabilities only after verifying the current Genie Agent and Unity
  Gateway contract
- translate routing descriptions into source descriptions and minimal global behavior

Do not simulate unsupported tool calls with prose. A nested supervisor is conditional when
each required child already has, or is separately migrated to, an eligible Genie Agent and
the resulting topology passes current checks. Creating or changing those child Agents is
not authorized by the root creation gate. Apps, serving endpoints, dashboards, arbitrary
code agents, or other non-equivalent tools are blockers unless current Genie Agent or MCP
capabilities provide a verified representation within the approved scope.

## Mutation gates

Each gate needs explicit in-chat approval naming its scope. A later gate is not implied by
an earlier one.

### Gate A: Source preparation

Applies only when the user approves named changes such as copying documents to a dedicated
managed volume or registering an MCP service. State every target object, data movement,
permission, cost or indexing implication, and verification step. If not approved, leave
the migration blocked.

### Gate B: Replacement creation

Before asking, show:

- chosen strategy: native KA migration or controlled rebuild, with the rejected option and
  reason
- new Agent title and workspace path
- warehouse
- exact source identifiers and volume paths
- existing sub-agents and their guidance, if any
- MCP connections, if any
- summarized structured context and global instruction
- for a controlled rebuild, the canonical complete creation-envelope hash
- for a native migration, the stable legacy revision/hash, documented migration omissions,
  automatically chosen fields, and expected post-migration verification
- expected indexing and validation work

Approval performs only the named native migration or creates only one new root Agent.
Immediately before mutation, re-fetch the stable legacy projection or revision. If it
differs from the planned value, stop without creating the target. Ensure the intended
target does not identify an existing Agent; never overwrite under a create approval.

For a controlled rebuild, define the complete creation envelope as normalized `title`,
`description`, `warehouse_id`, `parent_path`, and parsed `serialized_space`. Canonicalize
and hash that envelope before approval. After creation, read back every top-level field and
the full parsed configuration, recreate the envelope, and verify that it matches the
approved hash. Record the immutable target ID, envelope hash, and `serialized_space` hash.

For a native KA migration, acknowledge that target placement or warehouse selection may be
chosen by the product. After migration, read back the resulting top-level metadata and
full parsed configuration, hash the observed envelope, and compare every expected migrated
behavior and documented omission. A mismatch or unavailable read-back blocks cutover; it
does not authorize a corrective edit.

### Gate B2: Replacement configuration revision

Creation approval does not authorize later target edits. Before every revision, show the
current read-back envelope hash, exact structural diff, proposed complete envelope hash,
reason, affected validation cases, regression set, and rollback. Require fresh explicit
approval naming that revision. Apply only the approved replacement configuration, read it
back, verify the new envelope hash, and rerun the affected and regression cases. Updating a
sub-agent or creating another Agent requires its own separately scoped workflow.

### Gate C: Permission grants

Permissions are not inherited. Show the exact principals, target privileges, underlying
table/Metric View/volume/MCP permissions, warehouse permissions, and expected run-as-user
behavior. Apply only approved grants, then validate with every materially different
persona. Never broaden grants merely to make a test pass.

### Gate D: Caller cutover

Show each known caller, old endpoint/resource, new Agent API or MCP contract, credential
mode, response/streaming difference, owner, verification, and rollback action. Approval
applies only to the named callers. Update and verify them one by one; stop on a failed
caller rather than continuing the batch.

### Gate E: Legacy retirement

Retirement is last and separately approved. Confirm:

- target validation passed
- approved permissions and callers are verified
- no required caller remains on the legacy endpoint
- every `external-retention` artifact has verified location, access, ownership, and
  retention evidence, or the user explicitly accepts its loss
- the user accepts any remaining discovery unknowns
- a caller rollback plan exists
- the exact legacy ID and retirement action are stated

Prefer leaving the legacy resource intact until the user's chosen observation period or
operational acceptance event has completed. Never delete merely to free capacity.

## Validation protocol

Freeze the validation corpus before target creation. Use existing examples and real
acceptance questions, but keep them independent of target instructions and sample
questions. If no examples exist, define at least one representative question for each
required source or capability with the user or an authoritative owner.

For every case, record:

- question ID and required capability
- persona
- expected fact, action, source, or routing behavior
- legacy result when safely available
- target result
- citations or executed SQL where applicable
- outcome: `pass`, `fail`, `blocked`, or `needs_human_review`
- evidence and reviewer

Use Agent mode for document or combined data-and-document questions. Wait for indexing by
following the current `databricks-genie-agents` procedure; one successful document probe
does not prove every file is indexed. Do not treat infrastructure failures, absent grants,
or missing citations as passes. Validate every sub-agent routing or synthesis case in Agent
mode because Chat mode does not exercise sub-agents; a Chat-mode caller is incompatible
unless the approved design removes that dependency or the caller is migrated to Agent
mode.

Validation succeeds only when every required case passes or receives explicit human
acceptance with the limitation recorded. A fluent answer is not sufficient: check the
expected facts, authoritative source, citations, data result, and requested behavior.

## Concurrency and rollback

- Re-hash the stable legacy configuration projection, or compare its saved revision,
  before creation and before retirement. Compare volatile inventory separately.
- Re-fetch the complete target envelope before every target mutation; stop when its hash
  differs from the last accepted envelope hash.
- Before caller cutover, retain each caller's prior configuration through its normal
  version-control or deployment mechanism.
- On a failed caller change, restore that caller and verify the legacy path. Do not roll
  forward other callers automatically.
- A newly created target can be trashed only with separate approval naming its immutable
  ID. Failure does not authorize cleanup.
- Once the legacy resource is deleted, resource rollback may not be possible. Report this
  before retirement approval; never describe client rollback as full resource recovery.

## Terminal and headless behavior

Print the [migration card](migration-card.md) directly. In a headless run, emit only the
requested JSON or output-schema object. Keep raw configurations, document text, large SQL
results, and secrets out of stdout.

