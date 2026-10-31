"""Tests for the tools in mcp_server.py. These don't need the mcp package."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import analyze
import mcp_server

SAMPLE_LOGS = Path(__file__).parent / "sample_logs"
FLAKY_SIGNATURE = "ERROR uart_rx: framing error on byte <N>, stop bit low"


class SampleLogToolTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(mcp_server, "LOG_DIR", SAMPLE_LOGS)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_triage_gives_the_same_ranking_as_the_report(self):
        result = mcp_server.triage()
        self.assertEqual((result["total_runs"], result["failed_runs"]), (24, 14))
        self.assertEqual([group["priority"] for group in result["groups"]], ["High", "Medium", "Medium", "Low"])
        self.assertEqual(result["groups"][0]["next_step"], "Reproduce `i2s_loopback` with seed 1234 and debug")

    def test_results_can_be_sent_as_json(self):
        json.dumps(mcp_server.triage())
        json.dumps(mcp_server.get_group(FLAKY_SIGNATURE))

    def test_get_group_shows_fail_rate_and_example_errors(self):
        group = mcp_server.get_group(FLAKY_SIGNATURE)
        self.assertEqual(group["seeds"], [{"test": "uart_tx_rx", "seed": 4242, "fails": 2, "runs": 4}])
        self.assertEqual(len(group["first_errors"]), 2)
        self.assertIn("uart_tx_rx__seed4242__run1.log", group["logs"])

    def test_get_group_rejects_an_unknown_signature(self):
        with self.assertRaises(mcp_server.ToolError):
            mcp_server.get_group("no such signature")

    def test_read_log_returns_the_text_of_a_log_from_get_group(self):
        filename = mcp_server.get_group(FLAKY_SIGNATURE)["logs"][0]
        self.assertIn("RESULT: FAIL", mcp_server.read_log(filename))


class FolderLimitTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.logs = self.root / "logs"
        self.logs.mkdir()
        (self.root / "secret.log").write_text("TOP SECRET\n", encoding="utf-8")
        patcher = patch.object(mcp_server, "LOG_DIR", self.logs)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_read_log_refuses_paths_outside_the_folder(self):
        for name in ("../secret.log", "..\\secret.log", str(self.root / "secret.log")):
            with self.subTest(name=name), self.assertRaises(mcp_server.ToolError):
                mcp_server.read_log(name)

    def test_read_log_marks_a_cut_off_log(self):
        (self.logs / "long.log").write_text("line\n" * 305, encoding="utf-8")
        lines = mcp_server.read_log("long.log").splitlines()
        self.assertEqual(len(lines), mcp_server.MAX_LOG_LINES + 1)
        self.assertEqual(lines[-1], "... truncated, 5 more lines")


class StdoutTests(unittest.TestCase):
    def test_skip_warning_stays_off_stdout(self):
        # Over stdio, stdout carries the MCP protocol, so a stray print would break the connection.
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(io.StringIO()):
            analyze.read_run(Path("notes.log"))
        self.assertEqual(stdout.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
