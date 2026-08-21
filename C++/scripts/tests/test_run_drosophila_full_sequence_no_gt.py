from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT_ROOT = Path(__file__).resolve().parents[1]
if str(SCRIPT_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPT_ROOT))

from run_drosophila_full_sequence_no_gt import (  # noqa: E402
    config_closure,
    parse_csv_ints,
    parse_sequences,
    raw_jobs,
    runtime_input_identity,
)


class DrosophilaNoGroundTruthRunnerTests(unittest.TestCase):
    def test_raw_jobs_use_explicit_raw_paths_and_ignore_gt_sibling(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            raw = root / "01" / "t000.tif"
            raw.parent.mkdir()
            raw.write_bytes(b"raw")
            poison = root / "01_GT" / "TRA" / "man_track000.tif"
            poison.parent.mkdir(parents=True)
            poison.write_bytes(b"must not be read")

            jobs = raw_jobs(root, ["01"], [0])

            self.assertEqual([job["raw"] for job in jobs], [raw.resolve()])
            self.assertNotIn("_GT", str(jobs[0]["raw"]))
            self.assertNotIn("TRA", str(jobs[0]["raw"]))

    def test_sequence_parser_rejects_names_that_could_escape_raw_layout(self) -> None:
        self.assertEqual(parse_sequences("02,01,02"), ["01", "02"])
        for invalid in ("01_GT", "TRA", "../01", "1"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                parse_sequences(invalid)

    def test_config_closure_is_base_first_and_complete(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            base = root / "base.yaml"
            middle = root / "middle.yaml"
            entry = root / "entry.yaml"
            base.write_text("cellType: ellipsoid\n")
            middle.write_text("base_config: base.yaml\ncell_lumen:\n  x: 1\n")
            entry.write_text("base_config: middle.yaml\ncell_lumen:\n  y: 2\n")

            self.assertEqual(
                config_closure(entry),
                [base.resolve(), middle.resolve(), entry.resolve()],
            )

    def test_frame_range_parser_is_deterministic(self) -> None:
        self.assertEqual(parse_csv_ints("3,0-2,2"), [0, 1, 2, 3])

    def test_resume_identity_allows_worker_change_but_not_raw_change(self) -> None:
        first = {
            "prepared_at_utc": "first",
            "workers": 2,
            "binary": {"sha256": "binary"},
            "raw_inputs": [{"sha256": "raw-a"}],
        }
        resumed = {
            **first,
            "prepared_at_utc": "second",
            "workers": 1,
        }
        changed = {
            **resumed,
            "raw_inputs": [{"sha256": "raw-b"}],
        }

        self.assertEqual(runtime_input_identity(first), runtime_input_identity(resumed))
        self.assertNotEqual(runtime_input_identity(first), runtime_input_identity(changed))


if __name__ == "__main__":
    unittest.main()
