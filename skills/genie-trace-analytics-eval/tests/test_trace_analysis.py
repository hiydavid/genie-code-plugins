"""Offline tests for the Genie trace analytics helper."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "trace_analysis.py"
def _load_module():
    spec = importlib.util.spec_from_file_location("trace_analysis", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["trace_analysis"] = module
    spec.loader.exec_module(module)
    return module


trace_analysis = _load_module()


ROWS = [
    {
        "trace_id": "t1",
        "time": "2026-12-01T00:00:00Z",
        "product": "Genie One",
        "requester": "user-a",
        "workspace_id": "w1",
        "conversation_id": "c1",
        "prompt": "first question",
        "response": "first answer",
        "duration_ms": 100,
        "status_code": "STATUS_CODE_OK",
        "feedback_value": True,
        "dropped_attributes_count": 0,
    },
    {
        "trace_id": "t2",
        "time": "2026-12-01T00:01:00Z",
        "product": "Genie One",
        "requester": "user-a",
        "workspace_id": "w1",
        "conversation_id": "c1",
        "prompt": "follow up",
        "response": "second answer",
        "duration_ms": 300,
        "status_code": "STATUS_CODE_ERROR",
        "feedback_value": False,
        "payload_truncated": True,
        "dropped_attributes_count": 1,
    },
    {
        "trace_id": "t3",
        "time": "2026-12-01T01:00:00Z",
        "product": "Genie Code",
        "requester": "user-b",
        "workspace_id": "w1",
        "conversation_id": "c2",
        "prompt": json.dumps({"text": "run this"}),
        "response": json.dumps({"text": "done"}),
        "duration_ms": 200,
        "status_code": "STATUS_CODE_OK",
        "run_outcome": "success",
        "dropped_attributes_count": 0,
    },
]


class SummaryTests(unittest.TestCase):
    def test_summary_counts_and_percentiles(self):
        result = trace_analysis.summarize(ROWS)

        self.assertEqual(result["turns"], 3)
        self.assertEqual(result["conversations"], 2)
        self.assertEqual(result["active_users"], 2)
        self.assertEqual(result["errors"], 1)
        self.assertEqual(result["latency_ms"]["p50"], 200)
        self.assertEqual(result["latency_ms"]["p95"], 290)
        self.assertEqual(result["feedback"], {"positive": 1, "negative": 1})
        self.assertEqual(result["incomplete_turns"], 1)
        self.assertTrue(result["warnings"])


class SessionTests(unittest.TestCase):
    def test_sessions_group_order_and_redact_by_default(self):
        sessions = trace_analysis.build_sessions(ROWS, include_content=False)

        self.assertEqual(len(sessions), 2)
        first = next(session for session in sessions if session["conversation_id"] == "c1")
        self.assertEqual(first["trace_ids"], ["t1", "t2"])
        self.assertEqual(first["turn_count"], 2)
        self.assertTrue(first["negative_feedback"])
        self.assertTrue(first["turns"][0]["prompt"]["redacted"])
        self.assertNotIn("first question", json.dumps(first))

    def test_sessions_include_authorized_content_and_eval_record(self):
        sessions = trace_analysis.build_sessions(ROWS, include_content=True)
        code_session = next(
            session for session in sessions if session["product"] == "Genie Code"
        )

        self.assertEqual(code_session["turns"][0]["prompt"], {"text": "run this"})
        self.assertEqual(
            code_session["record"]["outputs"]["response"], '{"text":"done"}'
        )

    def test_structured_messages_are_canonical_strings_not_nested_content(self):
        row = {
            **ROWS[0],
            "prompt": json.dumps([{"role": "user", "content": "hello"}]),
            "response": json.dumps([{"role": "assistant", "content": "hi"}]),
        }

        session = trace_analysis.build_sessions([row], include_content=True)[0]

        message = session["record"]["inputs"]["conversation"][0]
        self.assertIsInstance(message["content"], str)
        self.assertEqual(
            json.loads(message["content"]), [{"role": "user", "content": "hello"}]
        )

    def test_same_conversation_id_in_another_workspace_stays_separate(self):
        other_workspace = {
            **ROWS[0],
            "trace_id": "t4",
            "workspace_id": "w2",
        }

        sessions = trace_analysis.build_sessions(
            [ROWS[0], other_workspace], include_content=False
        )

        self.assertEqual(len(sessions), 2)
        self.assertNotEqual(sessions[0]["session_id"], sessions[1]["session_id"])

    def test_missing_grouping_field_is_rejected(self):
        with self.assertRaisesRegex(trace_analysis.TraceAnalysisError, "conversation_id"):
            trace_analysis.build_sessions(
                [{**ROWS[0], "conversation_id": None}], include_content=False
            )

    def test_invalid_timestamp_is_rejected(self):
        with self.assertRaisesRegex(trace_analysis.TraceAnalysisError, "invalid turn timestamp"):
            trace_analysis.build_sessions(
                [{**ROWS[0], "time": "not-a-time"}], include_content=True
            )

    def test_cohorts_are_bounded_and_deterministic(self):
        sessions = trace_analysis.build_sessions(ROWS, include_content=False)
        negative = trace_analysis.select_sessions(
            sessions, cohort="negative-feedback", limit=5, seed=7, min_turns=2
        )
        baseline_a = trace_analysis.select_sessions(
            sessions, cohort="baseline", limit=2, seed=7, min_turns=1
        )
        baseline_b = trace_analysis.select_sessions(
            sessions, cohort="baseline", limit=2, seed=7, min_turns=1
        )

        self.assertEqual([item["conversation_id"] for item in negative], ["c1"])
        self.assertEqual(
            [item["session_id"] for item in baseline_a],
            [item["session_id"] for item in baseline_b],
        )


class ScorecardTests(unittest.TestCase):
    def test_scorecard_keeps_false_zero_missing_and_errors_distinct(self):
        rows = [
            {
                "session_id": "s1",
                "scores": {
                    "retention": {"value": True},
                    "quality": {"value": 0},
                },
            },
            {
                "session_id": "s2",
                "scores": {
                    "retention": {"value": False},
                    "quality": {"error": "judge timeout"},
                },
            },
            {"session_id": "s3", "scores": {"retention": {"value": None}}},
        ]

        result = trace_analysis.scorecard(rows)

        self.assertEqual(result["criteria"]["retention"]["evaluated"], 2)
        self.assertEqual(result["criteria"]["retention"]["positive_rate"], 0.5)
        self.assertEqual(result["criteria"]["retention"]["missing"], 1)
        self.assertEqual(result["criteria"]["quality"]["evaluated"], 1)
        self.assertEqual(result["criteria"]["quality"]["mean"], 0)
        self.assertEqual(result["criteria"]["quality"]["missing"], 1)
        self.assertEqual(result["criteria"]["quality"]["errors"], 1)

    def test_malformed_score_value_is_an_error_not_an_evaluation(self):
        result = trace_analysis.scorecard(
            [{"session_id": "s1", "scores": {"quality": {"value": "pass"}}}]
        )

        self.assertEqual(result["criteria"]["quality"]["evaluated"], 0)
        self.assertEqual(result["criteria"]["quality"]["invalid"], 1)
        self.assertEqual(result["criteria"]["quality"]["errors"], 1)
        self.assertEqual(result["sessions_with_any_error"], 1)


class CliTests(unittest.TestCase):
    def test_cli_outputs_clean_json(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "rows.json"
            input_path.write_text(json.dumps({"rows": ROWS}), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), "summarize", "--input", str(input_path)],
                check=False,
                capture_output=True,
                text=True,
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertEqual(json.loads(result.stdout)["turns"], 3)

    def test_sessions_cli_emits_top_level_records(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "rows.json"
            input_path.write_text(json.dumps({"rows": ROWS}), encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_PATH),
                    "sessions",
                    "--include-content",
                    "--input",
                    str(input_path),
                ],
                check=False,
                capture_output=True,
                text=True,
            )

        payload = json.loads(result.stdout)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(payload["records"]), len(payload["sessions"]))
        self.assertEqual(payload["records"][0], payload["sessions"][0]["record"])

    def test_redacted_sessions_are_not_marked_evaluation_ready(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "rows.json"
            input_path.write_text(json.dumps({"rows": ROWS}), encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_PATH),
                    "sessions",
                    "--input",
                    str(input_path),
                ],
                check=False,
                capture_output=True,
                text=True,
            )

        payload = json.loads(result.stdout)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(payload["evaluation_ready"])
        self.assertEqual(payload["records"], [])

    def test_cli_reports_validation_error_on_stderr(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT_PATH), "summarize"],
            input="{}",
            check=False,
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("expected one of object keys", result.stderr)


if __name__ == "__main__":
    unittest.main()

