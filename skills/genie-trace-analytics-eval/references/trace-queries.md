# Unified Genie Trace Query Contract

Use these patterns only after resolving the supplied table names and an inclusive UTC
start plus exclusive UTC end. Replace placeholders literally and retain the time bounds.
Do not copy prompts, responses, comments, or tool payloads into aggregate queries.

Official contracts:

- [Genie tracing](https://docs.databricks.com/aws/en/ai-gateway/genie-traces)
- [Unified trace table](https://docs.databricks.com/aws/en/ai-gateway/unified-trace-table)
- [Unified trace table reference](https://docs.databricks.com/aws/en/ai-gateway/unified-trace-table-reference)

## Root-turn projection

Use this CTE by default. The documented persistent `genie_turns` view uses the same
projection, but creating or replacing it is an approval-gated UC mutation.

```sql
WITH genie_turns AS (
  SELECT
    trace_id,
    time,
    date,
    CASE
      WHEN service_name = 'genie-code-agent' THEN 'Genie Code'
      ELSE 'Genie One'
    END AS product,
    attributes:['enduser.id']::STRING AS requester,
    attributes:workspace_id::STRING AS workspace_id,
    attributes:['gen_ai.conversation.id']::STRING AS conversation_id,
    attributes:['gen_ai.input.messages']::STRING AS prompt,
    attributes:['gen_ai.output.messages']::STRING AS response,
    attributes:['databricks.genie.channel']::STRING AS channel,
    attributes:['databricks.genie.scheduled_task_id']::STRING AS scheduled_task_id,
    attributes:['databricks.genie.error_code']::STRING AS error_code,
    attributes:['databricks.genie_code.run.outcome']::STRING AS run_outcome,
    attributes:['databricks.trace.payload_truncated']::BOOLEAN AS payload_truncated,
    dropped_attributes_count,
    status.code AS status_code,
    (end_time_unix_nano - start_time_unix_nano) / 1e6 AS duration_ms
  FROM <catalog>.<schema>.<otel_spans>
  WHERE (parent_span_id IS NULL OR parent_span_id = '')
    AND service_name IN ('Genie One', 'genie-code-agent')
    AND time >= TIMESTAMP '<start_utc>'
    AND time < TIMESTAMP '<end_utc>'
)
SELECT *
FROM genie_turns
LIMIT <bounded_limit>;
```

Attribute keys containing dots require bracket syntax. Backtick field access can silently
return `NULL`. A result limit does not replace the time predicate.

## Aggregate triage

Build aggregate queries over the CTE without `prompt` or `response`. Group only to the
grain needed by the request. Useful expressions are:

```sql
COUNT(*) AS turns,
COUNT(DISTINCT CONCAT_WS(':', workspace_id, product, conversation_id)) AS conversations,
COUNT(DISTINCT requester) AS active_users,
PERCENTILE_APPROX(duration_ms, 0.5) AS p50_duration_ms,
PERCENTILE_APPROX(duration_ms, 0.95) AS p95_duration_ms,
COUNT_IF(status_code = 'STATUS_CODE_ERROR'
  OR error_code IS NOT NULL
  OR run_outcome = 'error') AS error_turns,
COUNT_IF(payload_truncated OR dropped_attributes_count > 0) AS incomplete_turns
```

Report `cancelled`, `aborted`, `refusal`, and `handoff` separately from errors. Genie Code
`cancelled` and `aborted` turns can retain an OK or unset status.

## Latest feedback

The annotations table records changes. Deduplicate before joining to root turns:

```sql
WITH candidate_trace_ids AS (
  SELECT trace_id
  FROM genie_turns
),
latest_feedback AS (
  SELECT * EXCEPT (feedback_rank)
  FROM (
    SELECT
      annotations.annotation_id,
      annotations.target_id AS trace_id,
      annotations.value::BOOLEAN AS thumbs_up,
      annotations.comment,
      annotations.annotation_change_type,
      annotations.updated_at,
      ROW_NUMBER() OVER (
        PARTITION BY annotations.annotation_id
        ORDER BY annotations.updated_at DESC
      ) AS feedback_rank
    FROM <catalog>.<schema>.<otel_annotations> AS annotations
    INNER JOIN candidate_trace_ids AS candidates
      ON annotations.target_id = candidates.trace_id
    WHERE annotations.name = 'user_feedback'
      AND annotations.target_type = 'TRACE'
      AND annotations.updated_at >= TIMESTAMP '<start_utc>'
      AND annotations.updated_at < TIMESTAMP '<feedback_as_of_utc>'
  )
  WHERE feedback_rank = 1
    AND annotation_change_type <> 'delete'
)
```

Join `latest_feedback.trace_id` to the root turn `trace_id` and alias
`latest_feedback.thumbs_up` as `feedback_value` when feeding the deterministic helper.
Select comments only when the user authorizes feedback-content inspection. The feedback
result reflects the latest revision for each annotation from the trace-window start through
the explicit `feedback_as_of_utc` cutoff, which must be at or after `end_utc`; state that
cutoff. Restrict the join to the bounded candidate root trace IDs before selecting a
feedback cohort. If the live annotations schema differs, use `DESCRIBE` and adapt
explicitly rather than guessing.

## Tool spans

Tool calls are child spans linked by `trace_id` and `parent_span_id`. First aggregate
tool names, statuses, counts, and durations. Fetch arguments/results only for an approved,
bounded trace cohort. Genie One exports at most 128 tool spans per turn; absence beyond
that limit is not proof that no additional tool call occurred.

## Coverage limits

- Most traces arrive within seconds; a new table can take up to an hour.
- Delivery is best-effort and is not guaranteed for some 401, 403, 429, or 500 failures.
- Earlier traffic is not backfilled when tracing is enabled.
- A unified trace attribute is capped at 3 MiB; Genie One attributes are capped at
  180 KiB. Inspect truncation and dropped-attribute markers.
- Without a row filter, a reader with table access can see every traced service in the
  workspace. Recommend a dedicated schema and ABAC for shared access, but do not change
  either within this skill.

