#!/usr/bin/env python3
"""Compare the committed predictions of two sealed Hayes runs, without GT.

Usage: python3 verify_hayes_regression.py --reference OLD --new NEW --output JSON
Exit status: 0 equivalent, 1 prediction/input mismatch, 2 invalid evidence.

The tolerance is absolute 1e-9, with no relative tolerance. Frame/cell/edge
ordering and chosen-hypothesis ordering are immaterial. Candidate source order
within a cell is compared exactly. Solver diagnostics (including timings) and
the complete optimization trace are not compared; each trace must pass its own
seal. This checks repeatability, not biological accuracy or full replay parity.
Use evaluate_hayes_demo.py separately for all three GT matching criteria.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys


TOLERANCE = 1e-9
EXACT_CELL_FIELDS = ("parent_id", "event", "source_candidate_ids", "hypothesis_id")
EDGE_FIELDS = ("from_frame", "from_cell_id", "to_frame", "to_cell_id", "kind")


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(8 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def read_json(path, expected_hash=None):
    data = Path(path).read_bytes()
    actual = hashlib.sha256(data).hexdigest()
    if expected_hash is not None:
        require_hash(actual, expected_hash, str(path))
    value = json.loads(data, object_pairs_hook=unique_object,
                       parse_constant=lambda x: invalid(f"Nonfinite JSON number: {x}"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value, actual


def invalid(message):
    raise ValueError(message)


def require_hash(actual, expected, label):
    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError(f"Missing or malformed SHA256: {label}")
    if actual != expected:
        raise ValueError(f"SHA256 mismatch: {label}")


def local_path(root, value):
    if not isinstance(value, str) or not value or Path(value).is_absolute():
        raise ValueError(f"Expected a run-relative artifact path: {value!r}")
    path = (root / value).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"Artifact escapes run directory: {value}")
    return path


def frame_number(value):
    if type(value) is not int or value < 0:
        raise ValueError(f"Invalid frame number: {value!r}")
    return value


def identity(value, label):
    if not isinstance(value, str) or not value:
        raise ValueError(f"Missing or invalid {label}")
    return value


def identities(value, label):
    if not isinstance(value, list):
        raise ValueError(f"Expected list: {label}")
    result = [identity(v, label) for v in value]
    if len(set(result)) != len(result):
        raise ValueError(f"Duplicate identity: {label}")
    return result


def vector(value, size, label):
    if (not isinstance(value, list) or len(value) != size or
            any(type(x) not in (int, float) or not math.isfinite(x) for x in value)):
        raise ValueError(f"Expected {size} finite numbers: {label}")
    return value


def keyed(records, field, label):
    if not isinstance(records, list):
        raise ValueError(f"Expected list: {label}")
    result = {}
    for record in records:
        if not isinstance(record, dict):
            raise ValueError(f"Expected object: {label}")
        key = frame_number(record[field]) if field == "frame" else identity(record[field], label)
        if key in result:
            raise ValueError(f"Duplicate {label}: {key}")
        result[key] = record
    return result


def prediction_view(payload, manifest, captures):
    coordinate = payload["coordinate_system"]
    if coordinate.get("order") != "xyz" or coordinate.get("units") != "raw_voxel":
        raise ValueError("Predictions must declare raw_voxel XYZ coordinates")
    if coordinate != manifest["coordinate_system"]:
        raise ValueError("Lineage and manifest coordinate systems differ")
    frames = keyed(payload["frames"], "frame", "prediction frame")
    numbers = sorted(frames)
    if not numbers or numbers != list(range(numbers[0], numbers[-1] + 1)):
        raise ValueError("Expected nonempty consecutive prediction frames")
    if numbers != sorted(captures) or numbers[0] != manifest["start"] or numbers[-1] != manifest["end"]:
        raise ValueError("Manifest, captures and prediction frame scopes differ")
    cells = {}
    for frame, record in frames.items():
        cells[frame] = keyed(record["cells"], "cell_id", f"cell in frame {frame}")
        for cid, cell in cells[frame].items():
            label = f"frame {frame} cell {cid}"
            parent = cell["parent_id"]  # Missing and explicit null must not be conflated.
            if parent is not None:
                identity(parent, f"parent_id of {label}")
            identity(cell["event"], f"event of {label}")
            sources = identities(cell["source_candidate_ids"], f"sources of {label}")
            if not set(sources) <= captures[frame]["ids"]:
                raise ValueError(f"Unknown source candidate in {label}")
            if frame != numbers[0] or "hypothesis_id" in cell:
                identity(cell["hypothesis_id"], f"hypothesis of {label}")
            vector(cell["center_xyz"], 3, f"center of {label}")
            tensor = cell["shape_matrix"]
            if not isinstance(tensor, list) or len(tensor) != 3:
                raise ValueError(f"Expected 3x3 shape matrix: {label}")
            for row in tensor:
                vector(row, 3, f"shape matrix of {label}")
    edges = set()
    for record in payload["edges"]:
        edge = tuple(record[k] for k in EDGE_FIELDS)
        source, cid, target, child, kind = edge
        frame_number(source)
        frame_number(target)
        identity(cid, "edge source")
        identity(child, "edge target")
        if (source not in cells or target not in cells or target != source + 1 or
                cid not in cells[source] or child not in cells[target] or
                kind not in {"continuation", "division"}):
            raise ValueError(f"Invalid edge: {edge}")
        if edge in edges:
            raise ValueError(f"Duplicate edge: {edge}")
        edges.add(edge)
    decisions = keyed(payload["decisions"], "frame", "decision frame")
    if sorted(decisions) != numbers[1:]:
        raise ValueError("Expected one decision per frame after initialization")
    choices = {}
    for frame, decision in decisions.items():
        chosen = identities(decision["chosen_hypotheses"], f"chosen hypotheses in frame {frame}")
        choices[frame] = sorted(chosen)
        if any(cell["hypothesis_id"] not in chosen for cell in cells[frame].values()):
            raise ValueError(f"Cell hypothesis not chosen in frame {frame}")
        # Disappearance hypotheses have no output cell. Check the solver's
        # selection too, so they cannot silently vanish from the comparison.
        alternatives = decision.get("solver", {}).get("alternatives")
        if alternatives is not None:
            options = keyed(alternatives, "hypothesis_id", f"solver option in frame {frame}")
            if any(type(option["selected"]) is not bool for option in options.values()):
                raise ValueError("Invalid solver selected flag")
            selected = sorted(hid for hid, option in options.items() if option["selected"])
            if selected != choices[frame]:
                raise ValueError(f"Solver choices disagree in frame {frame}")
    return dict(coordinate_system=coordinate, cells=cells, edges=edges, choices=choices)


def load_run(directory):
    """Validate recorded artifacts before exposing predictions to comparison.

    Seals are integrity records, not cryptographic signatures or proof that GT
    was inaccessible. External raw TIFFs and installed code are not reopened.
    """
    root = Path(directory).resolve()
    seal_path = root / "prediction_seal.json"
    seal, seal_hash = read_json(seal_path)
    manifest, manifest_hash = read_json(root / "manifest.json", seal["manifest_sha256"])
    if manifest["status"] != "complete":
        raise ValueError(f"Run is not complete: {root}")
    lineage_path = local_path(root, manifest["lineage_file"])
    events_path = local_path(root, manifest["events_file"])
    lineage, lineage_hash = read_json(lineage_path, seal["lineage_sha256"])
    require_hash(lineage_hash, manifest["lineage_sha256"], "manifest lineage")
    digest, line_count, last = hashlib.sha256(), 0, b""
    with events_path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 << 20), b""):
            digest.update(block)
            line_count += block.count(b"\n")
            last = block[-1:]
    if last and last != b"\n":
        line_count += 1
    events_hash = digest.hexdigest()
    require_hash(events_hash, seal["events_sha256"], "seal events")
    require_hash(events_hash, manifest["events_sha256"], "manifest events")
    if line_count != manifest["event_count"]:
        raise ValueError("Trace line count differs from manifest event_count")
    if not seal.get("schema") or seal["schema"] != manifest["schema"] or seal["schema"] != lineage["schema"]:
        raise ValueError("Seal, manifest and lineage schemas differ")
    captures = {}
    frame_records = keyed(manifest["frames"], "frame", "manifest frame")
    for frame, record in frame_records.items():
        path = local_path(root, record["detections_path"])
        capture, capture_hash = read_json(path, record["detection_sha256"])
        if frame_number(capture["frame"]) != frame:
            raise ValueError(f"Detection frame differs from manifest: {frame}")
        ids = set(keyed(capture["cells"], "cell_id", f"candidate in frame {frame}"))
        image_hash = record["image_sha256"]
        require_hash(image_hash, image_hash, f"image hash in frame {frame}")
        captures[frame] = dict(ids=ids, detection_sha256=capture_hash,
                               image_sha256=image_hash, shape_zyx=record["shape_zyx"])
    if sha256(seal_path) != seal_hash:
        raise ValueError("Seal changed while reading run")
    view = prediction_view(lineage, manifest, captures)
    evidence = dict(path=str(root), seal_sha256=seal_hash, manifest_sha256=manifest_hash,
                    lineage_sha256=lineage_hash, events_sha256=events_hash,
                    event_count=line_count, detection_captures_verified=len(captures),
                    schema=lineage["schema"], frames=sorted(view["cells"]),
                    cells=sum(len(cells) for cells in view["cells"].values()),
                    edges=len(view["edges"]), decision_frames=len(view["choices"]))
    return view, captures, evidence


def compare_runs(reference, new):
    report = dict(schema="hayes_regression_comparison_v1", passed=False,
                  status="invalid_evidence", absolute_tolerance=TOLERANCE, relative_tolerance=0.,
                  comparison_scope="Committed identities, parents, events, source candidate IDs, cell hypothesis IDs, centers, full shape matrices, graph edges and chosen hypotheses; same sealed image hashes and native detection captures required.",
                  ignored="Object ordering, solver diagnostics including timings, trace contents between runs, runtime and config provenance differences. Each run's trace and manifest must independently match its seal.",
                  integrity_scope="Manifest, lineage, trace and native detection captures checked. External raw TIFFs, native CSV/log files and installed code are not rehashed. Seals are integrity records, not authenticated signatures or proof of GT isolation.",
                  biological_accuracy_claim=False, gt_read=False,
                  reference_path=str(Path(reference).resolve()), new_path=str(Path(new).resolve()))
    try:
        old, old_inputs, report["reference"] = load_run(reference)
        current, new_inputs, report["new"] = load_run(new)
    except (OSError, ValueError, KeyError, TypeError, OverflowError) as error:
        report["error"] = f"{type(error).__name__}: {error}"
        return report
    differences = []

    def exact(location, left, right):
        if left != right:
            differences.append(dict(field=location, reference=left, new=right))

    exact("coordinate_system", old["coordinate_system"], current["coordinate_system"])
    exact("frames", sorted(old["cells"]), sorted(current["cells"]))
    maximum = {"center_xyz": 0., "shape_matrix": 0.}
    compared_cells = 0
    for frame in sorted(old["cells"].keys() & current["cells"].keys()):
        for key in ("image_sha256", "shape_zyx", "detection_sha256"):
            exact(f"frame[{frame}].{key}", old_inputs[frame][key], new_inputs[frame][key])
        a, b = old["cells"][frame], current["cells"][frame]
        exact(f"frame[{frame}].cell_ids", sorted(a), sorted(b))
        for cid in sorted(a.keys() & b.keys()):
            compared_cells += 1
            prefix = f"frame[{frame}].cell[{cid}]"
            for key in EXACT_CELL_FIELDS:
                # Initialization omits hypothesis_id in the existing schema.
                exact(f"{prefix}.{key}", [key in a[cid], a[cid].get(key)],
                      [key in b[cid], b[cid].get(key)])
            for key in ("center_xyz", "shape_matrix"):
                av, bv = a[cid][key], b[cid][key]
                if key == "shape_matrix":
                    av, bv = sum(av, []), sum(bv, [])
                delta = max(abs(x - y) for x, y in zip(av, bv))
                maximum[key] = max(maximum[key], delta)
                if delta > TOLERANCE:
                    differences.append(dict(field=f"{prefix}.{key}", max_absolute_difference=delta,
                                            reference=a[cid][key], new=b[cid][key]))
    missing_edges = sorted(old["edges"] - current["edges"])
    extra_edges = sorted(current["edges"] - old["edges"])
    if missing_edges or extra_edges:
        differences.append(dict(field="edges", missing=missing_edges, extra=extra_edges))
    exact("decision_frames", sorted(old["choices"]), sorted(current["choices"]))
    for frame in sorted(old["choices"].keys() & current["choices"].keys()):
        exact(f"frame[{frame}].chosen_hypotheses", old["choices"][frame], current["choices"][frame])
    report.update(status="equivalent" if not differences else "mismatch", passed=not differences,
                  compared_cells=compared_cells, maximum_absolute_difference=maximum,
                  difference_count=len(differences), differences=differences)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--new", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="Comparison JSON file, outside either sealed run")
    args = parser.parse_args(argv)
    output = args.output.resolve()
    if any(output.is_relative_to(root.resolve()) for root in (args.reference, args.new)):
        parser.error("--output must be outside both sealed runs to preserve their evidence")
    report = compare_runs(args.reference, args.new)
    report["comparison_code_sha256"] = sha256(__file__)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    print(json.dumps({key: report[key] for key in ("passed", "status", "difference_count", "error") if key in report}))
    return 0 if report["passed"] else 2 if report["status"] == "invalid_evidence" else 1


if __name__ == "__main__":
    sys.exit(main())
