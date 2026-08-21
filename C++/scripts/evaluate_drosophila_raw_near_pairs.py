#!/usr/bin/env python3
"""Audit likely within-nucleus duplicate centers using raw-image evidence only.

This is intentionally separate from sparse TRA acceptance.  It reproduces the
detector's geometric ``near_pairs`` definition, then measures the raw intensity
saddle between each pair.  High bridge ratios indicate two centers separated
by only a shallow brightness valley; the reported ratio bands are diagnostics,
not labels or runtime thresholds.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
from typing import Iterable

import cv2
import numpy as np


DEFAULT_DATASET = Path(
    "/Volumes/T9/🦠Cell Universe/💿Data/"
    "Developing Drosophila Melanogaster embryo 7.08G"
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_csv_ints(text: str) -> list[int]:
    values: list[int] = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start, stop = map(int, part.split("-", 1))
            values.extend(range(start, stop + 1))
        else:
            values.append(int(part))
    return sorted(set(values))


def read_detections(path: Path, z_scale: float) -> list[dict]:
    detections = []
    with path.open(newline="") as handle:
        for index, row in enumerate(csv.DictReader(handle)):
            detections.append(
                {
                    "index": index,
                    "name": row["name"],
                    "x": float(row["x"]),
                    "y": float(row["y"]),
                    "z_raw": float(row["z"]),
                    "z_scaled": float(row["z"]) * z_scale,
                    "major_radius": float(row["majorRadius"]),
                }
            )
    return detections


def geometric_near_pairs(detections: list[dict]) -> list[tuple[int, int, float, float]]:
    """Match CellLumen::scoreCandidateCells near-pair logic exactly."""
    if len(detections) < 2:
        return []
    max_radius = max(item["major_radius"] for item in detections)
    cell_size = max(4.0, 0.55 * max_radius)
    buckets: dict[tuple[int, int], list[int]] = {}
    pairs: list[tuple[int, int, float, float]] = []
    for right, detection in enumerate(detections):
        key = (
            math.floor(detection["x"] / cell_size),
            math.floor(detection["y"] / cell_size),
        )
        for gx in range(key[0] - 1, key[0] + 2):
            for gy in range(key[1] - 1, key[1] + 2):
                for left in buckets.get((gx, gy), []):
                    other = detections[left]
                    threshold = max(
                        4.0,
                        0.55 * min(detection["major_radius"], other["major_radius"]),
                    )
                    dx = detection["x"] - other["x"]
                    dy = detection["y"] - other["y"]
                    dz = abs(detection["z_scaled"] - other["z_scaled"])
                    if dx * dx + dy * dy <= threshold * threshold and dz <= max(
                        10.0, 2.0 * threshold
                    ):
                        distance = math.sqrt(dx * dx + dy * dy + dz * dz)
                        pairs.append((left, right, threshold, distance))
        buckets.setdefault(key, []).append(right)
    pairs.sort()
    return pairs


def read_stack(path: Path) -> np.ndarray:
    ok, slices = cv2.imreadmulti(str(path), flags=cv2.IMREAD_UNCHANGED)
    if not ok or not slices:
        raise RuntimeError(f"failed to read raw TIFF: {path}")
    return np.stack(slices)


def trilinear_tube_values(
    volume: np.ndarray, start: dict, stop: dict, z_scale: float
) -> np.ndarray:
    dx = stop["x"] - start["x"]
    dy = stop["y"] - start["y"]
    dz_scaled = stop["z_scaled"] - start["z_scaled"]
    distance = math.sqrt(dx * dx + dy * dy + dz_scaled * dz_scaled)
    sample_count = max(9, min(81, int(math.ceil(distance * 1.5)) + 1))
    values = []
    depth, height, width = volume.shape
    for fraction in np.linspace(0.0, 1.0, sample_count):
        x = start["x"] + fraction * dx
        y = start["y"] + fraction * dy
        z = start["z_raw"] + fraction * (stop["z_raw"] - start["z_raw"])
        x0 = int(round(x))
        y0 = int(round(y))
        z0 = int(math.floor(z))
        z1 = min(depth - 1, z0 + 1)
        z0 = max(0, min(depth - 1, z0))
        alpha = max(0.0, min(1.0, z - math.floor(z)))
        x_lo, x_hi = max(0, x0 - 1), min(width, x0 + 2)
        y_lo, y_hi = max(0, y0 - 1), min(height, y0 + 2)
        plane0 = float(np.mean(volume[z0, y_lo:y_hi, x_lo:x_hi]))
        plane1 = float(np.mean(volume[z1, y_lo:y_hi, x_lo:x_hi]))
        values.append((1.0 - alpha) * plane0 + alpha * plane1)
    return np.asarray(values, dtype=np.float64)


def endpoint_core(volume: np.ndarray, detection: dict, z_scale: float) -> float:
    physical_radius = max(2.0, min(4.0, 0.22 * detection["major_radius"]))
    depth, height, width = volume.shape
    x0 = max(0, int(math.floor(detection["x"] - physical_radius)))
    x1 = min(width, int(math.ceil(detection["x"] + physical_radius)) + 1)
    y0 = max(0, int(math.floor(detection["y"] - physical_radius)))
    y1 = min(height, int(math.ceil(detection["y"] + physical_radius)) + 1)
    raw_z_radius = max(1.0, physical_radius / z_scale)
    z0 = max(0, int(math.floor(detection["z_raw"] - raw_z_radius)))
    z1 = min(depth, int(math.ceil(detection["z_raw"] + raw_z_radius)) + 1)
    patch = volume[z0:z1, y0:y1, x0:x1]
    zz, yy, xx = np.indices(patch.shape, dtype=np.float64)
    xx += x0
    yy += y0
    zz += z0
    mask = (
        (xx - detection["x"]) ** 2
        + (yy - detection["y"]) ** 2
        + ((zz - detection["z_raw"]) * z_scale) ** 2
        <= physical_radius**2
    )
    samples = patch[mask]
    if not samples.size:
        return float(volume[
            min(depth - 1, max(0, int(round(detection["z_raw"])))),
            min(height - 1, max(0, int(round(detection["y"])))),
            min(width - 1, max(0, int(round(detection["x"])))),
        ])
    return float(np.percentile(samples, 85.0))


def raw_pair_evidence(
    volume: np.ndarray,
    left: dict,
    right: dict,
    z_scale: float,
    frame_background: float,
) -> dict:
    line = trilinear_tube_values(volume, left, right, z_scale)
    trim = max(1, int(math.floor(0.15 * len(line))))
    interior = line[trim:-trim] if len(line) > 2 * trim else line
    saddle = float(np.min(interior))
    left_core = endpoint_core(volume, left, z_scale)
    right_core = endpoint_core(volume, right, z_scale)
    limiting_core = min(left_core, right_core)
    raw_ratio = saddle / limiting_core if limiting_core > 0 else 0.0
    denominator = limiting_core - frame_background
    background_ratio = (
        (saddle - frame_background) / denominator if denominator > 1e-9 else 0.0
    )
    return {
        "saddle_intensity": saddle,
        "left_core_intensity": left_core,
        "right_core_intensity": right_core,
        "frame_background": frame_background,
        "raw_bridge_ratio": raw_ratio,
        "background_normalized_bridge_ratio": background_ratio,
    }


def percentile_or_none(values: Iterable[float], q: float) -> float | None:
    values = list(values)
    return float(np.percentile(values, q)) if values else None


def parse_run(value: str) -> tuple[str, Path]:
    if "=" not in value:
        raise argparse.ArgumentTypeError("run must be LABEL=/absolute/run/path")
    label, raw_path = value.split("=", 1)
    if not label:
        raise argparse.ArgumentTypeError("run label cannot be empty")
    return label, Path(raw_path).resolve()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Measure Drosophila near-pair saddles from raw TIFF only."
    )
    parser.add_argument("--dataset-root", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--run", action="append", type=parse_run, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--sequences", default="01,02")
    parser.add_argument("--frames", default="0-49")
    parser.add_argument("--z-scale", type=float, default=5.0)
    args = parser.parse_args()
    sequences = sorted(set(part.strip() for part in args.sequences.split(",") if part.strip()))
    frames = parse_csv_ints(args.frames)
    args.output_dir.mkdir(parents=True, exist_ok=True)

    pair_rows: list[dict] = []
    frame_rows: list[dict] = []
    source_manifest: dict[str, dict] = {}
    for sequence in sequences:
        for frame in frames:
            raw_path = (args.dataset_root / sequence / f"t{frame:03d}.tif").resolve()
            if "_GT" in raw_path.parts or "TRA" in raw_path.parts:
                raise RuntimeError(f"ground-truth path rejected: {raw_path}")
            candidates = []
            for run_label, run_root in args.run:
                csv_path = run_root / f"seq{sequence}" / f"frame{frame:03d}.csv"
                if csv_path.is_file():
                    detections = read_detections(csv_path, args.z_scale)
                    pairs = geometric_near_pairs(detections)
                    candidates.append((run_label, csv_path, detections, pairs))
            if not candidates:
                continue

            volume = read_stack(raw_path)
            positive = volume[volume > 0]
            frame_background = float(np.percentile(positive, 20.0)) if positive.size else 0.0
            source_manifest[f"raw_seq{sequence}_frame{frame:03d}"] = {
                "path": str(raw_path),
                "sha256": sha256(raw_path),
                "size_bytes": raw_path.stat().st_size,
                "mtime_ns": raw_path.stat().st_mtime_ns,
            }
            for run_label, csv_path, detections, pairs in candidates:
                source_manifest[f"prediction_{run_label}_seq{sequence}_frame{frame:03d}"] = {
                    "path": str(csv_path),
                    "sha256": sha256(csv_path),
                    "size_bytes": csv_path.stat().st_size,
                    "mtime_ns": csv_path.stat().st_mtime_ns,
                }
                current_rows = []
                for left_index, right_index, threshold, distance in pairs:
                    left = detections[left_index]
                    right = detections[right_index]
                    evidence = raw_pair_evidence(
                        volume, left, right, args.z_scale, frame_background
                    )
                    row = {
                        "run": run_label,
                        "sequence": sequence,
                        "frame": frame,
                        "left_name": left["name"],
                        "right_name": right["name"],
                        "scaled_distance": distance,
                        "geometric_xy_threshold": threshold,
                        **evidence,
                    }
                    current_rows.append(row)
                    pair_rows.append(row)
                ratios = [row["background_normalized_bridge_ratio"] for row in current_rows]
                frame_rows.append(
                    {
                        "run": run_label,
                        "sequence": sequence,
                        "frame": frame,
                        "detected_count": len(detections),
                        "geometric_near_pairs": len(pairs),
                        "near_pairs_per_1000_detections": 1000.0 * len(pairs) / max(1, len(detections)),
                        "bridge_ratio_median": percentile_or_none(ratios, 50),
                        "bridge_ratio_p10": percentile_or_none(ratios, 10),
                        "bridge_ratio_p90": percentile_or_none(ratios, 90),
                        "shallow_bridge_ge_0_50": sum(value >= 0.50 for value in ratios),
                        "shallow_bridge_ge_0_65": sum(value >= 0.65 for value in ratios),
                        "shallow_bridge_ge_0_80": sum(value >= 0.80 for value in ratios),
                    }
                )
            del volume, positive

    pair_path = args.output_dir / "raw_near_pair_evidence.csv"
    frame_path = args.output_dir / "raw_near_pair_frame_summary.csv"
    if pair_rows:
        with pair_path.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(pair_rows[0]))
            writer.writeheader()
            writer.writerows(pair_rows)
    if frame_rows:
        with frame_path.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(frame_rows[0]))
            writer.writeheader()
            writer.writerows(frame_rows)

    aggregate = {}
    for run_label, _ in args.run:
        selected = [row for row in frame_rows if row["run"] == run_label]
        selected_pairs = [row for row in pair_rows if row["run"] == run_label]
        ratios = [row["background_normalized_bridge_ratio"] for row in selected_pairs]
        aggregate[run_label] = {
            "frames": len(selected),
            "detected_count": sum(row["detected_count"] for row in selected),
            "geometric_near_pairs": len(selected_pairs),
            "near_pairs_per_1000_detections": 1000.0 * len(selected_pairs) / max(
                1, sum(row["detected_count"] for row in selected)
            ),
            "bridge_ratio_median": percentile_or_none(ratios, 50),
            "bridge_ratio_p10": percentile_or_none(ratios, 10),
            "bridge_ratio_p90": percentile_or_none(ratios, 90),
            "shallow_bridge_ge_0_50": sum(value >= 0.50 for value in ratios),
            "shallow_bridge_ge_0_65": sum(value >= 0.65 for value in ratios),
            "shallow_bridge_ge_0_80": sum(value >= 0.80 for value in ratios),
        }
    with (args.output_dir / "raw_near_pair_summary.json").open("w") as handle:
        json.dump(
            {
                "evaluated_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                "protocol": (
                    "raw-only intensity saddle audit; ratio bands are diagnostics, "
                    "not biological labels or detector inputs"
                ),
                "z_scale": args.z_scale,
                "aggregate": aggregate,
                "sources": source_manifest,
            },
            handle,
            indent=2,
            sort_keys=True,
        )
        handle.write("\n")
    print(json.dumps(aggregate, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
