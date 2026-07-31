#!/usr/bin/env python3
"""Compare saved Pavac Cell Lumen results with manual review CSV files.

This script is intentionally separate from Cell Lumen. It runs after detection
and never provides manual coordinates to the detector.
"""

from __future__ import annotations

import argparse
import csv
import math
import re
from collections import deque
from pathlib import Path


def frame_from_manual_path(path: Path) -> int:
    initial_match = re.search(r"Initial_(\d+)", path.stem, re.IGNORECASE)
    if initial_match:
        return int(initial_match.group(1))
    frame_match = re.search(r"frame(\d+)", path.stem, re.IGNORECASE)
    if frame_match:
        return int(frame_match.group(1))
    leading_match = re.match(r"(\d+)(?:_|$)", path.stem)
    if leading_match:
        # Manual review files created before the Initial_NNN convention keep
        # the frame number at the beginning of the file name.
        return int(leading_match.group(1))
    raise ValueError(f"Cannot read frame number from {path}")


def read_manual(path: Path) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    with path.open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            if str(row.get("isTrash", "0")).lower() in {"1", "true", "yes"}:
                continue
            rows.append(
                {
                    "name": row["name"],
                    "x": float(row["x"]),
                    "y": float(row["y"]),
                    "z": float(row["displayZ"]),
                    "shape_valid": (
                        "uncertain" not in row["name"].lower()
                        and "shape confidence is low"
                        not in row.get("notes", "").lower()
                    ),
                    "radii": (
                        float(row["aRadius"]),
                        float(row["bRadius"]),
                        float(row["displayCRadius"]),
                    ),
                }
            )
    return rows


def read_detection(path: Path, output_z_scale: float) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    with path.open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            rows.append(
                {
                    "name": row["name"],
                    "x": float(row["x"]),
                    "y": float(row["y"]),
                    "z": float(row["z"]),
                    "radii": (
                        float(row["majorRadius"]),
                        float(row["bRadius"]),
                        float(row["minorRadius"]) / output_z_scale,
                    ),
                }
            )
    return rows


def center_distance(
    left: dict[str, object], right: dict[str, object], z_scale: float
) -> float:
    return math.dist(
        (
            float(left["x"]),
            float(left["y"]),
            float(left["z"]) * z_scale,
        ),
        (
            float(right["x"]),
            float(right["y"]),
            float(right["z"]) * z_scale,
        ),
    )


def match_centers(
    detections: list[dict[str, object]],
    manual: list[dict[str, object]],
    threshold: float,
    z_scale: float,
    dense_fraction: float,
) -> tuple[list[int], list[int]]:
    manual_nearest_distances: list[float] = []
    for manual_index, manual_row in enumerate(manual):
        neighbor_distances = [
            center_distance(manual_row, other_row, z_scale)
            for other_index, other_row in enumerate(manual)
            if other_index != manual_index
        ]
        manual_nearest_distances.append(
            min(neighbor_distances, default=float("inf"))
        )

    adjacency = [
        [
            manual_index
            for manual_index, manual_row in enumerate(manual)
            if center_distance(detection, manual_row, z_scale)
            <= min(
                threshold,
                (
                    dense_fraction * manual_nearest_distances[manual_index]
                    if dense_fraction > 0.0
                    else threshold
                ),
            )
        ]
        for detection in detections
    ]
    for detection_index, neighbors in enumerate(adjacency):
        neighbors.sort(
            key=lambda manual_index: center_distance(
                detections[detection_index], manual[manual_index], z_scale
            )
        )

    detection_match = [-1] * len(detections)
    manual_match = [-1] * len(manual)
    levels = [0] * len(detections)

    def breadth_first_search() -> bool:
        queue: deque[int] = deque()
        found_open_manual = False
        for detection_index, partner in enumerate(detection_match):
            if partner == -1:
                levels[detection_index] = 0
                queue.append(detection_index)
            else:
                levels[detection_index] = -1
        while queue:
            detection_index = queue.popleft()
            for manual_index in adjacency[detection_index]:
                next_detection = manual_match[manual_index]
                if next_detection == -1:
                    found_open_manual = True
                elif levels[next_detection] == -1:
                    levels[next_detection] = levels[detection_index] + 1
                    queue.append(next_detection)
        return found_open_manual

    def depth_first_search(detection_index: int) -> bool:
        for manual_index in adjacency[detection_index]:
            next_detection = manual_match[manual_index]
            if next_detection == -1 or (
                levels[next_detection] == levels[detection_index] + 1
                and depth_first_search(next_detection)
            ):
                detection_match[detection_index] = manual_index
                manual_match[manual_index] = detection_index
                return True
        levels[detection_index] = -1
        return False

    while breadth_first_search():
        for detection_index, partner in enumerate(detection_match):
            if partner == -1:
                depth_first_search(detection_index)
    return detection_match, manual_match


def analyze_frame(
    manual_path: Path,
    detection_path: Path,
    threshold: float,
    z_scale: float,
    output_z_scale: float,
    dense_fraction: float,
    details: bool,
) -> tuple[int, int, int]:
    manual = read_manual(manual_path)
    detections = read_detection(detection_path, output_z_scale)
    detection_match, manual_match = match_centers(
        detections, manual, threshold, z_scale, dense_fraction
    )
    missing = [index for index, partner in enumerate(manual_match) if partner == -1]
    extra = [index for index, partner in enumerate(detection_match) if partner == -1]
    matched_distances = [
        center_distance(detections[index], manual[partner], z_scale)
        for index, partner in enumerate(detection_match)
        if partner != -1
    ]
    axis_errors: list[float] = []
    volume_ratios: list[float] = []
    for detection_index, manual_index in enumerate(detection_match):
        if manual_index == -1:
            continue
        if not bool(manual[manual_index]["shape_valid"]):
            continue
        detection_radii = detections[detection_index]["radii"]
        manual_radii = manual[manual_index]["radii"]
        assert isinstance(detection_radii, tuple)
        assert isinstance(manual_radii, tuple)
        axis_errors.extend(
            abs(float(detection_radii[axis]) - float(manual_radii[axis]))
            for axis in range(3)
        )
        manual_volume = math.prod(float(radius) for radius in manual_radii)
        if manual_volume > 0.0:
            volume_ratios.append(
                math.prod(float(radius) for radius in detection_radii) / manual_volume
            )

    mean_distance = (
        sum(matched_distances) / len(matched_distances)
        if matched_distances
        else float("nan")
    )
    max_distance = max(matched_distances, default=float("nan"))
    axis_mae = sum(axis_errors) / len(axis_errors) if axis_errors else float("nan")
    sorted_volume_ratios = sorted(volume_ratios)
    volume_ratio = (
        sorted_volume_ratios[len(sorted_volume_ratios) // 2]
        if sorted_volume_ratios
        else float("nan")
    )
    frame = frame_from_manual_path(manual_path)
    print(
        f"frame={frame:03d} gt={len(manual)} detected={len(detections)} "
        f"matched={len(manual) - len(missing)} missing={len(missing)} extra={len(extra)} "
        f"center_mean={mean_distance:.3f} center_max={max_distance:.3f} "
        f"axis_mae={axis_mae:.3f} volume_ratio_median={volume_ratio:.3f} "
        f"dense_fraction={dense_fraction:.3f}"
    )

    if details:
        for manual_index in missing:
            manual_row = manual[manual_index]
            nearest = min(
                (
                    center_distance(detection, manual_row, z_scale),
                    detection,
                )
                for detection in detections
            )
            nearest_row = nearest[1]
            print(
                f"  MISSING {manual_row['name']} "
                f"gt=({manual_row['x']:.3f},{manual_row['y']:.3f},{manual_row['z']:.3f}) "
                f"nearest={nearest_row['name']} distance={nearest[0]:.3f} "
                f"det=({nearest_row['x']:.3f},{nearest_row['y']:.3f},{nearest_row['z']:.3f})"
            )
        for detection_index in extra:
            detection = detections[detection_index]
            nearest = min(
                (
                    center_distance(detection, manual_row, z_scale),
                    manual_row,
                )
                for manual_row in manual
            )
            nearest_row = nearest[1]
            print(
                f"  EXTRA {detection['name']} "
                f"det=({detection['x']:.3f},{detection['y']:.3f},{detection['z']:.3f}) "
                f"nearest={nearest_row['name']} distance={nearest[0]:.3f}"
            )
    return len(missing), len(extra), len(manual)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--human-dir", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--output-prefix", required=True)
    parser.add_argument("--threshold", type=float, default=18.0)
    parser.add_argument("--z-scale", type=float, default=4.0)
    parser.add_argument("--output-z-scale", type=float, default=4.0)
    parser.add_argument(
        "--dense-fraction",
        type=float,
        default=0.45,
        help=(
            "Limit each GT match radius to this fraction of its nearest GT "
            "spacing. Use 0 to disable the dense pair safety rule."
        ),
    )
    parser.add_argument("--details", action="store_true")
    parser.add_argument(
        "--expected-frames",
        default="",
        help=(
            "Comma separated frame numbers that must have both a manual CSV "
            "and a saved detection CSV. Missing frames make validation fail."
        ),
    )
    args = parser.parse_args()

    expected_frames = {
        int(value.strip())
        for value in args.expected_frames.split(",")
        if value.strip()
    }
    manual_by_frame: dict[int, Path] = {}
    for manual_path in sorted(args.human_dir.glob("*.csv")):
        frame = frame_from_manual_path(manual_path)
        if frame in manual_by_frame:
            raise ValueError(
                f"Duplicate manual frame {frame}: "
                f"{manual_by_frame[frame]} and {manual_path}"
            )
        manual_by_frame[frame] = manual_path

    total_missing = 0
    total_extra = 0
    total_manual = 0
    tested_frames = 0
    validated_frames: set[int] = set()
    for frame, manual_path in sorted(manual_by_frame.items()):
        detection_path = (
            args.output_root
            / f"{args.output_prefix}_f{frame:03d}"
            / "initial.csv"
        )
        if not detection_path.exists():
            continue
        missing, extra, manual_count = analyze_frame(
            manual_path,
            detection_path,
            args.threshold,
            args.z_scale,
            args.output_z_scale,
            args.dense_fraction,
            args.details,
        )
        total_missing += missing
        total_extra += extra
        total_manual += manual_count
        tested_frames += 1
        validated_frames.add(frame)
    missing_expected_frames = sorted(expected_frames - validated_frames)
    if missing_expected_frames:
        print(
            "missing_output_frames="
            + ",".join(f"{frame:03d}" for frame in missing_expected_frames)
        )
    print(
        f"summary frames={tested_frames} gt={total_manual} "
        f"missing={total_missing} extra={total_extra} threshold={args.threshold:g}"
    )
    return 0 if (
        tested_frames > 0
        and total_missing == 0
        and not missing_expected_frames
    ) else 1


if __name__ == "__main__":
    raise SystemExit(main())
