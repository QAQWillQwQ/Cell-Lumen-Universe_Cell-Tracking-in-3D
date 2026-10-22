"""Regression evidence must fail closed and detect identity changes at equal count."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/verify_hayes_regression.py"
SPEC = importlib.util.spec_from_file_location("hayes_regression", SCRIPT)
VERIFY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VERIFY)


def write(path, value):
    path.write_text(json.dumps(value) + "\n")


def cell(cid, candidate, x, event="initialization", hypothesis=None):
    value = dict(cell_id=cid, parent_id=None, event=event,
                 source_candidate_ids=[candidate], center_xyz=[x, 0., 0.],
                 shape_matrix=[[4., 0., 0.], [0., 3., 0.], [0., 0., 2.]])
    if hypothesis is not None:
        value["hypothesis_id"] = hypothesis
    return value


def fixture(root):
    root.mkdir()
    coordinate = dict(order="xyz", units="raw_voxel", spacing_xyz=[1., 1., 4.])
    first = [cell("a", "d1", 0.), cell("b", "d2", 10.)]
    second = [cell("a", "d1", 1., "continuation", "ha"),
              cell("b", "d2", 11., "continuation", "hb")]
    lineage = dict(schema="test_hayes", coordinate_system=coordinate, gt_reads=0,
                   frames=[dict(frame=1, cells=first), dict(frame=2, cells=second)],
                   edges=[dict(from_frame=1, from_cell_id=cid, to_frame=2,
                               to_cell_id=cid, kind="continuation") for cid in ("a", "b")],
                   decisions=[dict(frame=2, chosen_hypotheses=["ha", "hb"], solver=dict(
                       seconds=1., alternatives=[dict(hypothesis_id=h, selected=True) for h in ("ha", "hb")]))])
    frames = []
    for f in (1, 2):
        name = f"detections_{f}.json"
        write(root / name, dict(frame=f, cells=[dict(cell_id="d1"), dict(cell_id="d2")]))
        frames.append(dict(frame=f, detections_path=name,
                           detection_sha256=VERIFY.sha256(root / name),
                           image_sha256=str(f) * 64, shape_zyx=[5, 10, 20]))
    write(root / "lineage.json", lineage)
    (root / "events.jsonl").write_text('{"kind":"initialization"}\n')
    manifest = dict(schema="test_hayes", status="complete", coordinate_system=coordinate,
                    start=1, end=2, frames=frames, lineage_file="lineage.json",
                    events_file="events.jsonl", event_count=1)
    write(root / "manifest.json", manifest)
    reseal(root)


def reseal(root):
    manifest = json.loads((root / "manifest.json").read_text())
    manifest.update(lineage_sha256=VERIFY.sha256(root / "lineage.json"),
                    events_sha256=VERIFY.sha256(root / "events.jsonl"))
    write(root / "manifest.json", manifest)
    write(root / "prediction_seal.json", dict(schema=manifest["schema"],
          manifest_sha256=VERIFY.sha256(root / "manifest.json"),
          lineage_sha256=manifest["lineage_sha256"], events_sha256=manifest["events_sha256"]))


class RegressionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.old, self.new = self.root / "old", self.root / "new"
        fixture(self.old)
        fixture(self.new)

    def change_lineage(self, change):
        path = self.new / "lineage.json"
        value = json.loads(path.read_text())
        change(value)
        write(path, value)
        reseal(self.new)

    def report(self):
        return VERIFY.compare_runs(self.old, self.new)

    def assert_rejected(self, status):
        result = self.report()
        self.assertFalse(result["passed"])
        self.assertEqual(result["status"], status, result)
        return result

    def test_reordered_records_and_different_solver_timing_are_equivalent(self):
        def change(p):
            p["frames"].reverse()
            for frame in p["frames"]:
                frame["cells"].reverse()
            p["edges"].reverse()
            p["decisions"][0]["chosen_hypotheses"].reverse()
            p["decisions"][0]["solver"]["seconds"] = 500.
            p["decisions"][0]["solver"]["alternatives"].reverse()
        self.change_lineage(change)
        result = self.report()
        self.assertTrue(result["passed"], result)
        self.assertEqual(result["compared_cells"], 4)

    def test_each_sealed_file_tamper_rejected_before_comparison(self):
        for name in ("lineage.json", "events.jsonl", "manifest.json"):
            with self.subTest(name=name):
                path = self.new / name
                saved = path.read_bytes()
                path.write_bytes(saved + b" ")
                self.assert_rejected("invalid_evidence")
                path.write_bytes(saved)

    def test_capture_tamper_is_not_hidden_by_unchanged_top_level_seal(self):
        (self.new / "detections_1.json").write_text('{"frame":1,"cells":[]}')
        self.assert_rejected("invalid_evidence")

    def test_missing_seal_and_incomplete_run_fail_closed(self):
        seal = self.new / "prediction_seal.json"
        seal.unlink()
        self.assert_rejected("invalid_evidence")
        path = self.new / "manifest.json"
        value = json.loads(path.read_text())
        value["status"] = "running"
        write(path, value)
        reseal(self.new)
        self.assert_rejected("invalid_evidence")

    def test_missing_cell_cannot_pass_by_frame_totals_only(self):
        def change(p):
            p["frames"][0]["cells"].pop()
            p["frames"][1]["cells"].pop()
            p["edges"].pop()
        self.change_lineage(change)
        result = self.assert_rejected("mismatch")
        self.assertTrue(any(d["field"].endswith("cell_ids") for d in result["differences"]))

    def test_identity_change_at_equal_count_is_detected(self):
        def change(p):
            for f in p["frames"]:
                f["cells"][0]["cell_id"] = "renamed"
            p["edges"][0]["from_cell_id"] = "renamed"
            p["edges"][0]["to_cell_id"] = "renamed"
        self.change_lineage(change)
        self.assert_rejected("mismatch")

    def test_exact_cell_metadata_changes_are_detected(self):
        path = self.new / "lineage.json"
        original = json.loads(path.read_text())
        cases = {"parent_id": "other", "event": "merge_correction",
                 "source_candidate_ids": ["d2"]}
        for field, value in cases.items():
            with self.subTest(field=field):
                changed = copy.deepcopy(original)
                changed["frames"][1]["cells"][0][field] = value
                write(path, changed)
                reseal(self.new)
                result = self.assert_rejected("mismatch")
                self.assertTrue(any(d["field"].endswith(field) for d in result["differences"]))

    def test_geometry_uses_absolute_tolerance_for_all_tensor_entries(self):
        path = self.new / "lineage.json"
        original = json.loads(path.read_text())
        for field in ("center_xyz", "shape_matrix"):
            for delta, expected in ((0.5e-9, True), (2e-9, False)):
                with self.subTest(field=field, delta=delta):
                    changed = copy.deepcopy(original)
                    target = changed["frames"][0]["cells"][0][field]
                    if field == "shape_matrix":
                        target[0][1] += delta  # Off diagonal, not just radii.
                    else:
                        target[2] += delta
                    write(path, changed)
                    reseal(self.new)
                    self.assertEqual(self.report()["passed"], expected)

    def test_hypothesis_change_and_disappearance_choice_are_detected(self):
        def change(p):
            p["frames"][1]["cells"][0]["hypothesis_id"] = "new_hypothesis"
            d = p["decisions"][0]
            d["chosen_hypotheses"] = ["new_hypothesis", "hb", "disappearance"]
            d["solver"]["alternatives"] = [dict(hypothesis_id=h, selected=True) for h in d["chosen_hypotheses"]]
        self.change_lineage(change)
        result = self.assert_rejected("mismatch")
        self.assertTrue(any(d["field"].endswith("chosen_hypotheses") for d in result["differences"]))
        self.assertTrue(any(d["field"].endswith("hypothesis_id") for d in result["differences"]))

    def test_missing_edge_and_changed_kind_are_detected(self):
        self.change_lineage(lambda p: p["edges"].pop())
        self.assert_rejected("mismatch")
        self.change_lineage(lambda p: p["edges"][0].update(kind="division"))
        self.assert_rejected("mismatch")

    def test_duplicate_records_are_not_silently_collapsed(self):
        path = self.new / "lineage.json"
        original = json.loads(path.read_text())
        changes = [lambda p: p["frames"].append(p["frames"][0]),
                   lambda p: p["frames"][0]["cells"].append(p["frames"][0]["cells"][0]),
                   lambda p: p["edges"].append(p["edges"][0]),
                   lambda p: p["decisions"][0]["chosen_hypotheses"].append("ha")]
        for change in changes:
            changed = copy.deepcopy(original)
            change(changed)
            write(path, changed)
            reseal(self.new)
            self.assert_rejected("invalid_evidence")

    def test_nonfinite_geometry_and_missing_parent_are_rejected(self):
        self.change_lineage(lambda p: p["frames"][0]["cells"][0]["center_xyz"].__setitem__(0, float("nan")))
        self.assert_rejected("invalid_evidence")
        self.change_lineage(lambda p: p["frames"][0]["cells"][0]["center_xyz"].__setitem__(0, 0.))
        self.change_lineage(lambda p: p["frames"][0]["cells"][0].pop("parent_id"))
        self.assert_rejected("invalid_evidence")

    def test_empty_frame_sequence_is_not_a_vacuous_pass(self):
        self.change_lineage(lambda p: p.update(frames=[], edges=[], decisions=[]))
        self.assert_rejected("invalid_evidence")

    def test_same_predictions_from_different_raw_input_fail(self):
        path = self.new / "manifest.json"
        manifest = json.loads(path.read_text())
        manifest["frames"][0]["image_sha256"] = "a" * 64
        write(path, manifest)
        reseal(self.new)
        result = self.assert_rejected("mismatch")
        self.assertTrue(any(d["field"].endswith("image_sha256") for d in result["differences"]))

    def test_artifact_path_cannot_escape_run_directory(self):
        path = self.new / "manifest.json"
        manifest = json.loads(path.read_text())
        manifest["lineage_file"] = "../old/lineage.json"
        write(path, manifest)
        reseal(self.new)
        self.assert_rejected("invalid_evidence")

    def test_trace_count_and_solver_choice_inconsistency_are_rejected(self):
        (self.new / "events.jsonl").write_text('{"event":1}\n{"event":2}\n')
        reseal(self.new)
        self.assert_rejected("invalid_evidence")
        (self.new / "events.jsonl").write_text('{"event":1}\n')
        self.change_lineage(lambda p: p["decisions"][0]["solver"]["alternatives"][0].update(selected=False))
        self.assert_rejected("invalid_evidence")

    def test_cli_writes_evidence_and_returns_nonzero_for_mismatch(self):
        output = self.root / "result.json"
        command = [sys.executable, str(SCRIPT), "--reference", str(self.old),
                   "--new", str(self.new), "--output", str(output)]
        self.assertEqual(subprocess.run(command, capture_output=True).returncode, 0)
        self.change_lineage(lambda p: p["frames"][0]["cells"][0]["center_xyz"].__setitem__(0, 1.))
        self.assertEqual(subprocess.run(command, capture_output=True).returncode, 1)
        self.assertFalse(json.loads(output.read_text())["passed"])
        (self.new / "prediction_seal.json").unlink()
        self.assertEqual(subprocess.run(command, capture_output=True).returncode, 2)
        self.assertEqual(json.loads(output.read_text())["status"], "invalid_evidence")


if __name__ == "__main__":
    unittest.main()
