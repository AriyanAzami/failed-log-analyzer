"""Tests for analyze.py. Run with: python -m unittest"""

import unittest
from pathlib import Path
from unittest.mock import patch

import analyze


def make_run(test, seed, run, signature=None):
    """Build a run dict by hand. signature=None means the run passed."""
    return {
        "path": Path(f"{test}__seed{seed}__run{run}.log"),
        "test": test,
        "seed": seed,
        "run": run,
        "failed": signature is not None,
        "first_error": signature,
        "signature": signature,
    }


class NormalizeTests(unittest.TestCase):
    def test_same_bug_at_different_time_and_address_shares_a_signature(self):
        first = analyze.normalize("ERROR [t=1532ns] i2s_rx: FIFO overflow at 0x4000_1A2C")
        second = analyze.normalize("ERROR [t=9981ns] i2s_rx: FIFO overflow at 0x4000_3F10")
        self.assertEqual(first, second)
        self.assertEqual(first, "ERROR i2s_rx: FIFO overflow at <HEX>")

    def test_strips_seeds_file_lines_and_numbers_with_units(self):
        line = "FATAL [t=48210ns] pwr_ctrl: timeout after 5000ns (pwr_fsm.sv:318)   seed=7001"
        self.assertEqual(analyze.normalize(line), "FATAL pwr_ctrl: timeout after <N> (pwr_fsm.sv:<N>)")

    def test_strips_systemverilog_hex(self):
        line = "ERROR [t=1ns] scoreboard: expected 32'h0000_7FFF got 'hBEEF"
        self.assertEqual(analyze.normalize(line), "ERROR scoreboard: expected <HEX> got <HEX>")

    def test_keeps_digits_inside_block_names(self):
        line = "ERROR [t=1ns] i2s_rx: spi0 lost i2c_sensor"
        self.assertEqual(analyze.normalize(line), "ERROR i2s_rx: spi0 lost i2c_sensor")


class FirstErrorTests(unittest.TestCase):
    def test_returns_first_error_and_ignores_later_cascades(self):
        lines = ["INFO boot", "ERROR root cause", "ERROR cascade", "FATAL late cascade"]
        self.assertEqual(analyze.find_first_error(lines), "ERROR root cause")

    def test_returns_none_when_there_is_no_error_line(self):
        self.assertIsNone(analyze.find_first_error(["INFO boot", "RESULT: FAIL"]))


class RankingTests(unittest.TestCase):
    def test_score_formula(self):
        self.assertEqual(analyze.score_group(3, "consistent", "ERROR"), 3.0)
        self.assertEqual(analyze.score_group(2, "consistent", "FATAL"), 4.0)
        self.assertAlmostEqual(analyze.score_group(1, "flaky", "ERROR"), 0.4)

    def test_priority_thresholds(self):
        self.assertEqual(analyze.priority(3.0), "High")
        self.assertEqual(analyze.priority(2.9), "Medium")
        self.assertEqual(analyze.priority(1.0), "Medium")
        self.assertEqual(analyze.priority(0.8), "Low")

    def test_every_rerun_failing_is_consistent(self):
        runs = [make_run("a", 1, 1, "sig"), make_run("a", 1, 2, "sig")]
        self.assertEqual(analyze.build_groups(runs)[0]["status"], "consistent")

    def test_a_passing_rerun_makes_it_flaky(self):
        runs = [make_run("a", 1, 1, "sig"), make_run("a", 1, 2)]
        group = analyze.build_groups(runs)[0]
        self.assertEqual(group["status"], "flaky")
        self.assertEqual(group["seed_stats"], {("a", 1): (1, 2)})

    def test_a_different_seed_passing_does_not_make_it_flaky(self):
        runs = [make_run("a", 1, 1, "sig"), make_run("a", 2, 1)]
        self.assertEqual(analyze.build_groups(runs)[0]["status"], "consistent")

    def test_a_rerun_failing_differently_does_not_reproduce_the_signature(self):
        runs = [make_run("a", 1, 1, "sig one"), make_run("a", 1, 2, "sig two")]
        self.assertEqual([g["status"] for g in analyze.build_groups(runs)], ["flaky", "flaky"])

    def test_tests_are_counted_once_however_often_they_fail(self):
        runs = [make_run("a", 1, 1, "sig"), make_run("a", 1, 2, "sig"), make_run("a", 2, 1, "sig")]
        self.assertEqual(analyze.build_groups(runs)[0]["score"], 1.0)

    def test_fatal_signature_doubles_the_score(self):
        self.assertEqual(analyze.build_groups([make_run("a", 1, 1, "FATAL sig")])[0]["score"], 2.0)

    def test_groups_are_sorted_best_first(self):
        runs = [make_run("a", 1, 1, "small"), make_run("b", 1, 1, "big"), make_run("c", 1, 1, "big")]
        self.assertEqual([g["signature"] for g in analyze.build_groups(runs)], ["big", "small"])

    def test_single_run_failure_asks_for_confirmation(self):
        group = analyze.build_groups([make_run("a", 7, 1, "sig")])[0]
        self.assertIn("to confirm", analyze.next_step(group))


class ReadRunTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(__file__).parent / "sample_logs"

    def test_parses_name_result_and_signature(self):
        run = analyze.read_run(self.folder / "dma_audio_buffer__seed2048__run2.log")
        self.assertEqual((run["test"], run["seed"], run["run"]), ("dma_audio_buffer", 2048, 2))
        self.assertTrue(run["failed"])
        self.assertEqual(run["signature"], "ERROR i2s_rx: FIFO overflow at <HEX>")

    def test_passing_run_has_no_signature(self):
        run = analyze.read_run(self.folder / "uart_tx_rx__seed4242__run2.log")
        self.assertFalse(run["failed"])
        self.assertIsNone(run["signature"])

    def test_unexpected_filename_is_skipped_with_a_warning(self):
        with patch("builtins.print") as mock_print:
            self.assertIsNone(analyze.read_run(Path("notes.log")))
        mock_print.assert_called_once()


class SampleLogsTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(__file__).parent / "sample_logs"

    def test_report_has_a_summary_and_links_back_to_the_logs(self):
        runs = analyze.read_runs(self.folder)
        report = analyze.build_report(analyze.build_groups(runs), runs, self.folder.parent / "report.md")
        self.assertIn("**24 runs, 14 failed, 4 failure groups.**", report)
        self.assertIn("(sample_logs/i2s_loopback__seed1234__run1.log)", report)

    def test_shared_bug_ranks_high_and_flaky_failure_ranks_low(self):
        groups = analyze.build_groups(analyze.read_runs(self.folder))
        by_priority = {group["priority"]: group for group in groups}

        self.assertEqual(groups[0]["signature"], "ERROR i2s_rx: FIFO overflow at <HEX>")
        self.assertEqual(by_priority["High"]["tests"], ["dma_audio_buffer", "i2s_loopback", "npu_kws_inference"])
        self.assertEqual(by_priority["High"]["status"], "consistent")
        self.assertEqual(by_priority["High"]["example"].name, "i2s_loopback__seed1234__run1.log")
        self.assertEqual(by_priority["Low"]["status"], "flaky")
        self.assertEqual(len(groups), 4)  # cascades must not create extra groups


if __name__ == "__main__":
    unittest.main()
