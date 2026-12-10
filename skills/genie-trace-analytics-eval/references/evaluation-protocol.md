# Trace-Grounded Evaluation Protocol

Use this protocol only after aggregate triage has selected a bounded cohort and the user
has authorized inspection of its conversation content. Evaluation creates MLflow artifacts
and can incur judge-model cost; obtain explicit approval for the experiment, scorer suite,
judge model, session limit, and cost boundary before starting it.

## Prepare sessions

1. Query only selected root trace IDs and necessary neighboring turns inside the original
   time bounds.
2. Group by `(workspace_id, product, conversation_id)` and order by event time plus trace ID.
   Never combine a conversation ID across workspaces or products.
3. Preserve source trace IDs, feedback state, truncation markers, and execution outcomes.
4. Exclude or separately label sessions with missing earlier context, ambiguous ordering,
   missing conversation IDs, truncated content, or fewer than the requested turn count.
5. Use `trace_analysis.py sessions --include-content` only when content authorization is
   present. Pass the command's top-level `records` array to MLflow; do not pass the
   enclosing object, nested `sessions`, or raw OTEL rows.

## Choose scorers

List and reuse the intended experiment's registered scorers first. Preserve their model,
definition, and version. Check installed MLflow signatures and `required_columns`.

- Use deterministic scoring for execution status, required fields, expected tool names,
  or exact structural rules.
- Use an approved custom judge for context retention or grounded SQL/tool behavior when
  the normalized conversation record contains the necessary evidence.
- Use boolean, numeric, or `yes`/`no` values. Do not use `pass`/`fail`, which can disappear
  from aggregate metrics.
- Prefer `databricks:/system.ai.<model>` with compatible MLflow when selecting a new
  Databricks judge. Never silently change an existing judge model or provider.
- Session built-ins have their own trace/session contract. Enable
  `ConversationCompleteness`, `UserFrustration`, or `KnowledgeRetention` only when the
  installed API accepts the reconstructed record shape. Unsupported is a reported outcome,
  not permission to fake an MLflow trace or substitute a different scorer.

## Pilot and execute

Run exactly the same mode and scorers on three representative sessions, or the smaller
approved total. After loading the helper output as `prepared`, call
`mlflow.genai.evaluate(data=prepared["records"], scorers=scorers)` without `predict_fn`;
this prevents live Genie replay.

Inspect every pilot row. Stop before the full evaluation when:

- scorer authentication or model access fails;
- an applicable scorer returns only errors or missing values;
- the installed session/scorer contract rejects the records;
- selected content is missing, truncated, or incorrectly ordered;
- the evaluation would exceed the approved session or cost boundary.

Zero, `False`, and `no` are valid quality failures. Keep pilot runs and label them; do not
delete MLflow artifacts unless the user explicitly requests deletion.

## Verify and report

Verify a fresh run in the intended experiment and reconcile every selected session to one
row-level result. Preserve run and trace links, scorer versions, judge model, values,
rationales, missing scores, skipped scores, and errors. Report scorer coverage separately
from quality pass rates and state all telemetry/session coverage limitations.

