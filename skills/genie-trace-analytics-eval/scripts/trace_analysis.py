#!/usr/bin/env python3
"""Deterministic local processing for bounded Genie trace query results."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import random
import sys
from typing import Any, Iterable


class TraceAnalysisError(ValueError):
    """Raised when input cannot satisfy the deterministic processing contract."""


def _read_json(path: str) -> Any:
    try:
        if path == "-":
            return json.load(sys.stdin)
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise TraceAnalysisError(f"cannot read JSON input: {exc}") from exc


def _items(payload: Any, keys: tuple[str, ...]) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        values = payload
    elif isinstance(payload, dict):
        values = next((payload[key] for key in keys if key in payload), None)
        if values is None:
            raise TraceAnalysisError(f"expected one of object keys: {', '.join(keys)}")
    else:
        raise TraceAnalysisError("input must be a JSON array or object")
    if not isinstance(values, list) or any(not isinstance(item, dict) for item in values):
        raise TraceAnalysisError("input records must be a JSON array of objects")
    return values


def _is_present(value: Any) -> bool:
    return value is not None and value != ""


def _as_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def _feedback(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    normalized = str(value).strip().lower()
    if normalized in {"true", "1", "yes", "up", "positive"}:
        return True
    if normalized in {"false", "0", "no", "down", "negative"}:
        return False
    return None


def _is_error(row: dict[str, Any]) -> bool:
    status = str(row.get("status_code") or "").upper()
    outcome = str(row.get("run_outcome") or "").lower()
    return (
        status == "STATUS_CODE_ERROR"
        or _is_present(row.get("error_code"))
        or outcome == "error"
    )


def _percentile(values: Iterable[float], percentile: float) -> float | None:
    ordered = sorted(values)
    if not ordered:
        return None
    position = (len(ordered) - 1) * percentile
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def _number(value: float | None) -> float | None:
    return None if value is None else round(value, 3)


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    products: Counter[str] = Counter()
    outcomes: Counter[str] = Counter()
    conversations: set[tuple[str, str, str]] = set()
    requesters: set[str] = set()
    durations: list[float] = []
    positive = 0
    negative = 0
    errors = 0
    incomplete = 0
    missing_conversation_id = 0

    for row in rows:
        product = str(row.get("product") or "Unknown")
        products[product] += 1
        workspace_id = str(row.get("workspace_id") or "")
        conversation_id = str(row.get("conversation_id") or "")
        if conversation_id:
            conversations.add((workspace_id, product, conversation_id))
        else:
            missing_conversation_id += 1
        if _is_present(row.get("requester")):
            requesters.add(str(row["requester"]))
        duration = _as_float(row.get("duration_ms"))
        if duration is not None:
            durations.append(duration)
        feedback = _feedback(row.get("feedback_value"))
        positive += feedback is True
        negative += feedback is False
        errors += _is_error(row)
        incomplete += _truthy(row.get("payload_truncated")) or (
            (_as_float(row.get("dropped_attributes_count")) or 0) > 0
        )
        outcome = str(row.get("run_outcome") or "").lower()
        if outcome:
            outcomes[outcome] += 1

    warnings = []
    if missing_conversation_id:
        warnings.append(f"{missing_conversation_id} turn(s) lack conversation_id")
    if incomplete:
        warnings.append(f"{incomplete} turn(s) have truncated or dropped trace data")

    return {
        "turns": len(rows),
        "conversations": len(conversations),
        "active_users": len(requesters),
        "products": dict(sorted(products.items())),
        "outcomes": dict(sorted(outcomes.items())),
        "errors": errors,
        "error_rate": round(errors / len(rows), 6) if rows else None,
        "feedback": {"positive": positive, "negative": negative},
        "latency_ms": {
            "p50": _number(_percentile(durations, 0.5)),
            "p95": _number(_percentile(durations, 0.95)),
            "observed": len(durations),
        },
        "incomplete_turns": incomplete,
        "warnings": warnings,
    }


def _timestamp(value: Any) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        timestamp = float(value)
        if math.isfinite(timestamp):
            return timestamp
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            parsed = None
        if parsed is not None:
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.timestamp()
    raise TraceAnalysisError(f"invalid turn timestamp: {value!r}")


def _sort_key(row: dict[str, Any]) -> tuple[float, str]:
    return _timestamp(row.get("time")), str(row.get("trace_id") or "")


def _content(value: Any, include_content: bool) -> Any:
    if isinstance(value, str):
        raw = value
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            parsed = value
    else:
        parsed = value
        raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    if include_content:
        return parsed
    encoded = raw.encode("utf-8")
    return {
        "redacted": True,
        "bytes": len(encoded),
        "sha256": hashlib.sha256(encoded).hexdigest(),
    }


def _message_content(value: Any) -> str:
    parsed = _content(value, include_content=True)
    if isinstance(parsed, str):
        return parsed
    return json.dumps(parsed, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _session_id(key: tuple[str, str, str]) -> str:
    canonical = json.dumps(key, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]


def build_sessions(
    rows: list[dict[str, Any]], *, include_content: bool
) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for index, row in enumerate(rows):
        missing = [
            field
            for field in ("workspace_id", "product", "conversation_id", "trace_id", "time")
            if not _is_present(row.get(field))
        ]
        if missing:
            raise TraceAnalysisError(
                f"row {index} missing required session field(s): {', '.join(missing)}"
            )
        if not _is_present(row.get("prompt")) or not _is_present(row.get("response")):
            raise TraceAnalysisError(f"row {index} missing prompt or response content")
        try:
            _timestamp(row["time"])
        except TraceAnalysisError as exc:
            raise TraceAnalysisError(f"row {index} has {exc}") from exc
        key = (
            str(row["workspace_id"]),
            str(row["product"]),
            str(row["conversation_id"]),
        )
        grouped[key].append(row)

    sessions = []
    for key in sorted(grouped):
        turns = sorted(grouped[key], key=_sort_key)
        messages = []
        normalized_turns = []
        feedback_values = []
        durations = []
        for turn in turns:
            prompt = _content(turn.get("prompt"), include_content)
            response = _content(turn.get("response"), include_content)
            prompt_message = (
                _message_content(turn.get("prompt")) if include_content else prompt
            )
            response_message = (
                _message_content(turn.get("response")) if include_content else response
            )
            messages.extend(
                [
                    {"role": "user", "content": prompt_message},
                    {"role": "assistant", "content": response_message},
                ]
            )
            feedback = _feedback(turn.get("feedback_value"))
            if feedback is not None:
                feedback_values.append(feedback)
            duration = _as_float(turn.get("duration_ms"))
            if duration is not None:
                durations.append(duration)
            normalized_turns.append(
                {
                    "trace_id": str(turn["trace_id"]),
                    "time": turn["time"],
                    "prompt": prompt,
                    "response": response,
                    "duration_ms": duration,
                    "error": _is_error(turn),
                    "feedback": feedback,
                    "incomplete": _truthy(turn.get("payload_truncated"))
                    or ((_as_float(turn.get("dropped_attributes_count")) or 0) > 0),
                }
            )
        session_identifier = _session_id(key)
        sessions.append(
            {
                "session_id": session_identifier,
                "content_included": include_content,
                "workspace_id": key[0],
                "product": key[1],
                "conversation_id": key[2],
                "turn_count": len(turns),
                "trace_ids": [str(turn["trace_id"]) for turn in turns],
                "error_count": sum(turn["error"] for turn in normalized_turns),
                "negative_feedback": any(value is False for value in feedback_values),
                "incomplete": any(turn["incomplete"] for turn in normalized_turns),
                "p95_duration_ms": _number(_percentile(durations, 0.95)),
                "turns": normalized_turns,
                "record": {
                    "inputs": {"conversation": messages[:-1]},
                    "outputs": {"response": messages[-1]["content"] if messages else None},
                    "metadata": {
                        "session_id": session_identifier,
                        "workspace_id": key[0],
                        "product": key[1],
                        "conversation_id": key[2],
                        "trace_ids": [str(turn["trace_id"]) for turn in turns],
                    },
                },
            }
        )
    return sessions


def select_sessions(
    sessions: list[dict[str, Any]], *, cohort: str, limit: int, seed: int, min_turns: int
) -> list[dict[str, Any]]:
    eligible = [session for session in sessions if int(session.get("turn_count", 0)) >= min_turns]
    if cohort == "negative-feedback":
        eligible = [session for session in eligible if session.get("negative_feedback") is True]
        eligible.sort(key=lambda item: str(item.get("session_id")))
    elif cohort == "errors":
        eligible = [session for session in eligible if int(session.get("error_count", 0)) > 0]
        eligible.sort(key=lambda item: str(item.get("session_id")))
    elif cohort == "high-latency":
        eligible = [
            session
            for session in eligible
            if _as_float(session.get("p95_duration_ms")) is not None
        ]
        eligible.sort(
            key=lambda item: (
                -float(item["p95_duration_ms"]),
                str(item.get("session_id")),
            )
        )
    elif cohort == "baseline":
        eligible.sort(key=lambda item: str(item.get("session_id")))
        random.Random(seed).shuffle(eligible)
    else:
        raise TraceAnalysisError(f"unsupported cohort: {cohort}")
    return eligible[:limit]


def _score_entry(value: Any) -> tuple[Any, str | None, str | None]:
    if isinstance(value, dict):
        return value.get("value"), value.get("error"), value.get("rationale")
    return value, None, None


def _positive(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    normalized = str(value).strip().lower()
    if normalized in {"yes", "true"}:
        return True
    if normalized in {"no", "false"}:
        return False
    return None


def _score_kind(value: Any) -> str | None:
    if _positive(value) is not None:
        return "boolean"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return "numeric" if math.isfinite(float(value)) else None
    return None


def _score_has_error(value: Any) -> bool:
    score, error, _ = _score_entry(value)
    return error is not None or (score is not None and _score_kind(score) is None)


def scorecard(rows: list[dict[str, Any]]) -> dict[str, Any]:
    criteria = sorted(
        {
            str(name)
            for row in rows
            for name in (row.get("scores") or {}).keys()
        }
    )
    result: dict[str, Any] = {}
    for criterion in criteria:
        evaluated = 0
        errors = 0
        invalid = 0
        missing = 0
        positives = 0
        boolean_values = 0
        numeric_values = []
        for row in rows:
            scores = row.get("scores") or {}
            if criterion not in scores:
                missing += 1
                continue
            value, error, _ = _score_entry(scores[criterion])
            if error:
                errors += 1
                continue
            if value is None:
                missing += 1
                continue
            kind = _score_kind(value)
            if kind is None:
                invalid += 1
                errors += 1
                continue
            evaluated += 1
            if kind == "boolean":
                positive = _positive(value)
                boolean_values += 1
                positives += positive
            else:
                numeric_values.append(float(value))
        result[criterion] = {
            "evaluated": evaluated,
            "positive": positives if boolean_values else None,
            "positive_rate": round(positives / boolean_values, 6) if boolean_values else None,
            "mean": _number(sum(numeric_values) / len(numeric_values)) if numeric_values else None,
            "missing": missing,
            "errors": errors,
            "invalid": invalid,
        }
    return {
        "selected_sessions": len(rows),
        "criteria": result,
        "sessions_with_any_error": sum(
            any(_score_has_error(value) for value in (row.get("scores") or {}).values())
            for row in rows
        ),
    }


def _markdown(command: str, payload: dict[str, Any]) -> str:
    if command == "summarize":
        latency = payload["latency_ms"]
        feedback = payload["feedback"]
        lines = [
            "# Genie Trace Summary",
            "",
            f"- Turns: {payload['turns']}",
            f"- Conversations: {payload['conversations']}",
            f"- Active users: {payload['active_users']}",
            f"- Errors: {payload['errors']} ({payload['error_rate']})",
            f"- p50 / p95 duration: {latency['p50']} / {latency['p95']} ms",
            f"- Positive / negative feedback: {feedback['positive']} / {feedback['negative']}",
            f"- Incomplete turns: {payload['incomplete_turns']}",
        ]
        lines.extend(f"- Warning: {warning}" for warning in payload["warnings"])
        return "\n".join(lines)
    if command == "scorecard":
        lines = [
            "# Genie Evaluation Scorecard",
            "",
            "| Criterion | Evaluated | Positive Rate | Mean | Missing | Errors |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ]
        for name, values in payload["criteria"].items():
            lines.append(
                f"| {name} | {values['evaluated']} | {values['positive_rate']} | "
                f"{values['mean']} | {values['missing']} | {values['errors']} |"
            )
        return "\n".join(lines)
    return json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=True)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name in ("summarize", "sessions", "select", "scorecard"):
        subparser = subparsers.add_parser(name)
        subparser.add_argument("--input", default="-", help="JSON file or - for stdin")
        subparser.add_argument("--format", choices=("json", "markdown"), default="json")
        if name == "sessions":
            subparser.add_argument("--include-content", action="store_true")
        if name == "select":
            subparser.add_argument(
                "--cohort",
                choices=("negative-feedback", "errors", "high-latency", "baseline"),
                required=True,
            )
            subparser.add_argument("--limit", type=int, default=20)
            subparser.add_argument("--seed", type=int, default=0)
            subparser.add_argument("--min-turns", type=int, default=2)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        payload = _read_json(args.input)
        if args.command == "summarize":
            output = summarize(_items(payload, ("rows",)))
        elif args.command == "sessions":
            sessions = build_sessions(
                _items(payload, ("rows",)), include_content=args.include_content
            )
            output = {
                "content_included": args.include_content,
                "evaluation_ready": args.include_content,
                "sessions": sessions,
                "records": (
                    [session["record"] for session in sessions]
                    if args.include_content
                    else []
                ),
            }
        elif args.command == "select":
            if args.limit < 1 or args.min_turns < 1:
                raise TraceAnalysisError("limit and min-turns must be positive")
            selected = select_sessions(
                _items(payload, ("sessions",)),
                cohort=args.cohort,
                limit=args.limit,
                seed=args.seed,
                min_turns=args.min_turns,
            )
            evaluation_ready = bool(selected) and all(
                session.get("content_included") is True for session in selected
            )
            output = {
                "cohort": args.cohort,
                "seed": args.seed if args.cohort == "baseline" else None,
                "min_turns": args.min_turns,
                "evaluation_ready": evaluation_ready,
                "sessions": selected,
                "records": (
                    [session["record"] for session in selected]
                    if evaluation_ready
                    else []
                ),
            }
        else:
            output = scorecard(_items(payload, ("rows", "results")))
    except TraceAnalysisError as exc:
        print(json.dumps({"error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2

    if args.format == "markdown":
        print(_markdown(args.command, output))
    else:
        print(json.dumps(output, sort_keys=True, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

