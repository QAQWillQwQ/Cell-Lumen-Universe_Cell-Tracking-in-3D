#!/usr/bin/env python3
"""Generic opt-in multi-instance Cell Lumen FineShape segmentation.

This executable generalizes the measured-body ideas reviewed in the A549 V4/V5
prototypes without modifying those frozen single-cell scripts. It reads every
Cell Lumen candidate, computes local contrast once, reconstructs a center-led
TIFF evidence body, clips that body with the candidate's rotation-aware PCA
ellipsoid, and assigns every accepted voxel to exactly one final instance.

Candidate reconciliation is deliberately separate from segmentation. In the
default diagnostic mode it records duplicate evidence proposals but never
changes the validated detector CSV or the number of output labels. Applying a
merge requires an additional explicit flag and writes a new reconciled CSV.
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

import prototype_a549_fine_shape_v2 as core
import prototype_a549_fine_shape_center_only_v4 as center_only


AXIAL_EVIDENCE_GATE_EMPTY_ERROR = (
    "Center-only axial evidence gate rejected every body slice"
)


@dataclass(frozen=True)
class Candidate:
    source_index: int
    name: str
    row: dict[str, str]
    x: float
    y: float
    z: float
    radius_a: float
    radius_b: float
    radius_c: float
    theta_x: float
    theta_y: float
    theta_z: float


@dataclass
class Proposal:
    candidate: Candidate
    evidence_roi: "Roi"
    evidence: np.ndarray
    segmentation_roi: "Roi"
    upper_bound: np.ndarray
    body: np.ndarray
    union: np.ndarray
    score: np.ndarray
    candidate_axial_seed_fallback_used: bool
    candidate_axial_seed_normal_fraction: float
    candidate_axial_seed_fallback_fraction: float
    candidate_axial_seed_applied_fraction: float
    error: str = ""


@dataclass(frozen=True, order=True)
class Roi:
    """Half-open ZYX bounds for one sparse proposal array.

    Multi-instance volumes can contain hundreds of cells. Keeping one full
    boolean and float volume per candidate multiplies memory by the candidate
    count even though each proposal occupies only a small local neighborhood.
    Every Proposal array below therefore carries explicit global bounds and is
    stored only inside those bounds.
    """

    z0: int
    z1: int
    y0: int
    y1: int
    x0: int
    x1: int

    @property
    def shape(self) -> tuple[int, int, int]:
        return (self.z1 - self.z0, self.y1 - self.y0, self.x1 - self.x0)

    @property
    def slices(self) -> tuple[slice, slice, slice]:
        return (
            slice(self.z0, self.z1),
            slice(self.y0, self.y1),
            slice(self.x0, self.x1),
        )

    def is_empty(self) -> bool:
        return self.z0 >= self.z1 or self.y0 >= self.y1 or self.x0 >= self.x1


def intersect_roi(left: Roi, right: Roi) -> Roi | None:
    overlap = Roi(
        max(left.z0, right.z0),
        min(left.z1, right.z1),
        max(left.y0, right.y0),
        min(left.y1, right.y1),
        max(left.x0, right.x0),
        min(left.x1, right.x1),
    )
    return None if overlap.is_empty() else overlap


def union_rois(rois: list[Roi]) -> Roi:
    if not rois:
        raise ValueError("Cannot form a union ROI from an empty list")
    return Roi(
        min(roi.z0 for roi in rois),
        max(roi.z1 for roi in rois),
        min(roi.y0 for roi in rois),
        max(roi.y1 for roi in rois),
        min(roi.x0 for roi in rois),
        max(roi.x1 for roi in rois),
    )


def relative_slices(container: Roi, child: Roi) -> tuple[slice, slice, slice]:
    """Return slices that place a global child ROI inside its container ROI."""

    if (
        child.z0 < container.z0
        or child.z1 > container.z1
        or child.y0 < container.y0
        or child.y1 > container.y1
        or child.x0 < container.x0
        or child.x1 > container.x1
    ):
        raise ValueError(f"ROI {child} is not contained by {container}")
    return (
        slice(child.z0 - container.z0, child.z1 - container.z0),
        slice(child.y0 - container.y0, child.y1 - container.y0),
        slice(child.x0 - container.x0, child.x1 - container.x0),
    )


def crop_nonzero(mask: np.ndarray) -> tuple[Roi, np.ndarray]:
    """Crop one global mask to its exact nonzero bounds without copying a volume."""

    z_indices = np.flatnonzero(np.any(mask, axis=(1, 2)))
    if z_indices.size == 0:
        raise RuntimeError("Cannot create a sparse ROI from an empty mask")
    y_indices = np.flatnonzero(np.any(mask, axis=(0, 2)))
    x_indices = np.flatnonzero(np.any(mask, axis=(0, 1)))
    roi = Roi(
        int(z_indices[0]),
        int(z_indices[-1]) + 1,
        int(y_indices[0]),
        int(y_indices[-1]) + 1,
        int(x_indices[0]),
        int(x_indices[-1]) + 1,
    )
    # Copy only the compact local proposal. The center-only helper currently
    # returns a full volume, which becomes eligible for release immediately
    # after this crop instead of being retained once per candidate.
    return roi, np.asarray(mask[roi.slices], dtype=bool).copy()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--cell-csv", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--z-scale", type=float, default=1.0)
    parser.add_argument("--voxel-size-z", type=float, default=1.0)
    parser.add_argument("--voxel-size-y", type=float, default=1.0)
    parser.add_argument("--voxel-size-x", type=float, default=1.0)
    parser.add_argument("--signal-sigma", type=float, default=1.0)
    parser.add_argument("--background-sigma", type=float, default=12.0)
    parser.add_argument("--high-percentile", type=float, default=97.0)
    parser.add_argument("--low-percentile", type=float, default=92.0)
    parser.add_argument("--anchor-distance", type=float, default=2.5)
    parser.add_argument("--boundary-detail-distance", type=float, default=6.0)
    parser.add_argument("--min-high-voxels", type=int, default=3)
    parser.add_argument("--min-far-voxels", type=int, default=5)
    parser.add_argument("--min-far-linearity", type=float, default=1.4)
    parser.add_argument("--connectivity-mode", choices=("six3d", "slice2d"), default="six3d")
    parser.add_argument("--axial-margin-voxels", type=float, default=-1.0)
    parser.add_argument("--local-density-radius", type=int, default=1)
    parser.add_argument("--min-lateral-support-voxels", type=int, default=2)
    parser.add_argument("--strong-local-min-high-voxels", type=int, default=2)
    parser.add_argument("--strong-local-min-high-fraction", type=float, default=0.10)
    parser.add_argument("--max-weak-distance", type=float, default=1.0)
    parser.add_argument("--cross-z-radius", type=int, default=2)
    parser.add_argument("--cross-z-min-overlap", type=float, default=0.25)
    parser.add_argument("--cross-z-min-high-voxels", type=int, default=2)
    parser.add_argument("--cross-z-min-high-fraction", type=float, default=0.10)
    parser.add_argument("--cross-z-min-correlation", type=float, default=0.40)
    parser.add_argument("--cross-z-min-axial-profile-fraction", type=float, default=0.35)
    parser.add_argument("--cross-z-max-centroid-shift", type=float, default=0.50)
    parser.add_argument("--cross-z-min-area-ratio", type=float, default=0.33)
    parser.add_argument("--cross-z-max-area-ratio", type=float, default=3.0)
    parser.add_argument("--center-body-close-radius-pixels", type=int, default=2)
    parser.add_argument("--center-body-min-slice-area", type=int, default=20)
    parser.add_argument("--center-body-seed-tolerance-pixels", type=float, default=20.0)
    parser.add_argument("--center-body-propagation-dilation-pixels", type=int, default=3)
    parser.add_argument("--center-body-min-overlap", type=float, default=0.12)
    parser.add_argument("--center-body-min-area-ratio", type=float, default=0.15)
    parser.add_argument("--center-body-max-area-ratio", type=float, default=4.0)
    parser.add_argument("--center-body-min-axial-evidence-fraction", type=float, default=0.30)
    parser.add_argument(
        "--candidate-axial-seed-fallback-enabled",
        action="store_true",
        default=False,
    )
    parser.add_argument(
        "--candidate-axial-seed-fallback-fraction",
        type=float,
        default=0.20,
    )
    parser.add_argument(
        "--surface-continuous-bound-v3-sidecar-enabled",
        action="store_true",
        default=False,
    )
    parser.add_argument("--upper-bound-scale", type=float, default=1.0)
    parser.add_argument("--multi-instance-enabled", action="store_true", default=False)
    parser.add_argument("--competitive-ownership-enabled", action="store_true", default=False)
    parser.add_argument("--reconciliation-enabled", action="store_true", default=False)
    parser.add_argument("--reconciliation-diagnostic-only", action="store_true", default=False)
    parser.add_argument("--reconciliation-apply", action="store_true", default=False)
    parser.add_argument("--reconciliation-min-evidence-iou", type=float, default=0.95)
    parser.add_argument("--reconciliation-min-evidence-containment", type=float, default=0.98)
    return parser.parse_args()


def validate_args(args: argparse.Namespace) -> None:
    center_only.validate_args(args)
    if not args.multi_instance_enabled:
        raise ValueError("Multi-instance FineShape is default-off; pass --multi-instance-enabled")
    if not args.competitive_ownership_enabled:
        raise ValueError("Multi-instance output requires --competitive-ownership-enabled")
    if args.upper_bound_scale <= 0.0 or not np.isfinite(args.upper_bound_scale):
        raise ValueError("upper_bound_scale must be finite and positive")
    validate_candidate_axial_seed_fallback(args)
    for name in ("reconciliation_min_evidence_iou", "reconciliation_min_evidence_containment"):
        value = float(getattr(args, name))
        if not 0.0 <= value <= 1.0:
            raise ValueError(f"{name} must be between zero and one")
    if args.reconciliation_apply and (
        not args.reconciliation_enabled or args.reconciliation_diagnostic_only
    ):
        raise ValueError(
            "Reconciliation apply requires --reconciliation-enabled without diagnostic-only"
        )


def validate_candidate_axial_seed_fallback(args: argparse.Namespace) -> None:
    """Validate the opt-in retry without changing the default-off path."""

    if not args.candidate_axial_seed_fallback_enabled:
        return
    normal_fraction = float(args.center_body_min_axial_evidence_fraction)
    fallback_fraction = float(args.candidate_axial_seed_fallback_fraction)
    if (
        not np.isfinite(fallback_fraction)
        or fallback_fraction < 0.0
        or fallback_fraction >= normal_fraction
    ):
        raise ValueError(
            "candidate_axial_seed_fallback_fraction must be finite and in "
            "[0, center_body_min_axial_evidence_fraction); 0.20 is the "
            "recommended Pavac late-frame starting value"
        )


def _row_float(row: dict[str, str], names: tuple[str, ...], default: float | None = None) -> float:
    for name in names:
        value = row.get(name)
        if value not in (None, ""):
            parsed = float(value)
            if not np.isfinite(parsed):
                raise ValueError(f"Non-finite {name}: {value!r}")
            return parsed
    if default is not None:
        return float(default)
    raise ValueError(f"Missing required numeric field: {'/'.join(names)}")


def read_candidates(path: Path) -> tuple[list[str], list[Candidate]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or ())
        rows = [dict(row) for row in reader]
    if not rows:
        raise RuntimeError(f"Cell Lumen CSV contains no candidates: {path}")
    candidates: list[Candidate] = []
    seen_names: set[str] = set()
    for source_index, row in enumerate(rows, start=1):
        name = str(row.get("name") or f"cell_{source_index:04d}")
        if name in seen_names:
            raise RuntimeError(f"Duplicate Cell Lumen candidate name: {name}")
        seen_names.add(name)
        radius_a = _row_float(row, ("majorRadius", "aRadius", "radiusA"))
        radius_b = _row_float(row, ("bRadius", "radiusB"), radius_a)
        radius_c = _row_float(row, ("minorRadius", "cRadius", "radiusC"))
        if min(radius_a, radius_b, radius_c) <= 0.0:
            raise RuntimeError(f"Candidate {name} has a non-positive radius")
        candidates.append(Candidate(
            source_index=source_index,
            name=name,
            row=row,
            x=_row_float(row, ("x", "center_x")),
            y=_row_float(row, ("y", "center_y")),
            z=_row_float(row, ("z", "center_z")),
            radius_a=radius_a,
            radius_b=radius_b,
            radius_c=radius_c,
            theta_x=_row_float(row, ("theta_x", "thetaX"), 0.0),
            theta_y=_row_float(row, ("theta_y", "thetaY"), 0.0),
            theta_z=_row_float(row, ("theta_z", "thetaZ"), 0.0),
        ))
    return fieldnames, candidates


def rotation_matrix(candidate: Candidate) -> np.ndarray:
    cx, sx = np.cos(candidate.theta_x), np.sin(candidate.theta_x)
    cy, sy = np.cos(candidate.theta_y), np.sin(candidate.theta_y)
    cz, sz = np.cos(candidate.theta_z), np.sin(candidate.theta_z)
    return np.asarray([
        [cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx],
        [sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx],
        [-sy, cy * sx, cy * cx],
    ], dtype=np.float64)


def rotated_ellipsoid_upper_bound(
    shape: tuple[int, int, int],
    candidate: Candidate,
    z_scale: float,
    upper_bound_scale: float,
) -> tuple[Roi, np.ndarray, np.ndarray]:
    """Return one local PCA ellipsoid in Cell Lumen's scaled-Z coordinates."""

    z_count, rows, cols = shape
    maximum_radius = max(candidate.radius_a, candidate.radius_b, candidate.radius_c)
    raw_z_radius = maximum_radius * upper_bound_scale / z_scale
    z0 = max(0, int(np.floor(candidate.z - raw_z_radius - 1)))
    z1 = min(z_count, int(np.ceil(candidate.z + raw_z_radius + 1)) + 1)
    y0 = max(0, int(np.floor(candidate.y - maximum_radius * upper_bound_scale - 1)))
    y1 = min(rows, int(np.ceil(candidate.y + maximum_radius * upper_bound_scale + 1)) + 1)
    x0 = max(0, int(np.floor(candidate.x - maximum_radius * upper_bound_scale - 1)))
    x1 = min(cols, int(np.ceil(candidate.x + maximum_radius * upper_bound_scale + 1)) + 1)
    roi = Roi(z0, z1, y0, y1, x0, x1)
    if roi.is_empty():
        raise RuntimeError(f"Candidate {candidate.name} lies outside the TIFF volume")
    zz, yy, xx = np.indices((z1 - z0, y1 - y0, x1 - x0), dtype=np.float64)
    world = np.stack((
        xx + x0 - candidate.x,
        yy + y0 - candidate.y,
        (zz + z0 - candidate.z) * z_scale,
    ), axis=-1)
    local = world @ rotation_matrix(candidate)
    normalized = np.sqrt(
        (local[..., 0] / (candidate.radius_a * upper_bound_scale)) ** 2
        + (local[..., 1] / (candidate.radius_b * upper_bound_scale)) ** 2
        + (local[..., 2] / (candidate.radius_c * upper_bound_scale)) ** 2
    )
    local_upper = normalized <= 1.0
    return roi, local_upper, normalized.astype(np.float32)


def build_proposal(
    raw: np.ndarray,
    contrast: np.ndarray,
    low: np.ndarray,
    high: np.ndarray,
    candidate: Candidate,
    args: argparse.Namespace,
) -> Proposal:
    (
        evidence_global,
        _axial_evidence,
        _metrics,
        fallback_used,
        applied_axial_fraction,
    ) = center_only_body_with_candidate_axial_seed_fallback(
        contrast,
        low,
        high,
        candidate,
        args,
    )
    evidence_roi, evidence = crop_nonzero(evidence_global)
    upper_roi, upper_local, score_local = rotated_ellipsoid_upper_bound(
        raw.shape, candidate, args.z_scale, args.upper_bound_scale
    )
    segmentation_roi = intersect_roi(evidence_roi, upper_roi)
    if segmentation_roi is None:
        raise RuntimeError("TIFF evidence does not overlap the rotated PCA upper-bound ROI")
    evidence_segmentation = evidence[relative_slices(evidence_roi, segmentation_roi)]
    upper = upper_local[relative_slices(upper_roi, segmentation_roi)].copy()
    score = score_local[relative_slices(upper_roi, segmentation_roi)].copy()
    body = evidence_segmentation & upper
    if not np.any(body):
        raise RuntimeError("TIFF evidence does not overlap the rotated PCA upper bound")
    # Pavac V1 intentionally stops at the measured body. The A549 protrusion
    # path remains available in its frozen V5 script; adding exterior growth to
    # crowded multi-cell fields requires a separate cross-instance validation.
    return Proposal(
        candidate=candidate,
        evidence_roi=evidence_roi,
        evidence=evidence,
        segmentation_roi=segmentation_roi,
        upper_bound=upper,
        body=body,
        union=body.copy(),
        score=score,
        candidate_axial_seed_fallback_used=fallback_used,
        candidate_axial_seed_normal_fraction=float(
            args.center_body_min_axial_evidence_fraction
        ),
        candidate_axial_seed_fallback_fraction=float(
            args.candidate_axial_seed_fallback_fraction
        ),
        candidate_axial_seed_applied_fraction=applied_axial_fraction,
    )


def center_only_body_with_candidate_axial_seed_fallback(
    contrast: np.ndarray,
    low: np.ndarray,
    high: np.ndarray,
    candidate: Candidate,
    args: argparse.Namespace,
) -> tuple[np.ndarray, np.ndarray, list[dict[str, float | int]], bool, float]:
    """Retry only the known empty axial seed gate with an explicit lower limit."""

    normal_fraction = float(args.center_body_min_axial_evidence_fraction)
    common_arguments = {
        "center_x": candidate.x,
        "center_y": candidate.y,
        "center_z": candidate.z,
        "close_radius": args.center_body_close_radius_pixels,
        "min_slice_area": args.center_body_min_slice_area,
        "seed_tolerance": args.center_body_seed_tolerance_pixels,
        "propagation_dilation": args.center_body_propagation_dilation_pixels,
        "min_overlap": args.center_body_min_overlap,
        "min_area_ratio": args.center_body_min_area_ratio,
        "max_area_ratio": args.center_body_max_area_ratio,
        "min_lateral_support_voxels": args.min_lateral_support_voxels,
        "local_density_radius": args.local_density_radius,
    }
    try:
        body, axial_evidence, metrics = center_only.center_only_body(
            contrast,
            low,
            high,
            min_axial_evidence_fraction=normal_fraction,
            **common_arguments,
        )
        return body, axial_evidence, metrics, False, normal_fraction
    except RuntimeError as exc:
        if (
            not args.candidate_axial_seed_fallback_enabled
            or str(exc) != AXIAL_EVIDENCE_GATE_EMPTY_ERROR
        ):
            raise

    fallback_fraction = float(args.candidate_axial_seed_fallback_fraction)
    # A dim center slice can sit below the normal axial fraction in late dense
    # frames even while the same center-led contour run has valid TIFF evidence.
    # This opt-in retry changes only that one threshold. Every other exception,
    # and a retry that still fails, continues to abort the complete frame.
    body, axial_evidence, metrics = center_only.center_only_body(
        contrast,
        low,
        high,
        min_axial_evidence_fraction=fallback_fraction,
        **common_arguments,
    )
    return body, axial_evidence, metrics, True, fallback_fraction


def evidence_pair_metrics(left: Proposal, right: Proposal) -> tuple[int, int, int, float, float]:
    left_count = int(np.count_nonzero(left.evidence))
    right_count = int(np.count_nonzero(right.evidence))
    overlap = intersect_roi(left.evidence_roi, right.evidence_roi)
    if overlap is None:
        intersection = 0
    else:
        # Evidence proposals have independent local origins. Pair metrics must
        # align their common global ROI before Boolean comparison; comparing the
        # compact arrays directly either broadcasts incorrectly or measures
        # unrelated voxels that happen to share local indices.
        left_overlap = left.evidence[relative_slices(left.evidence_roi, overlap)]
        right_overlap = right.evidence[relative_slices(right.evidence_roi, overlap)]
        intersection = int(np.count_nonzero(left_overlap & right_overlap))
    union = left_count + right_count - intersection
    iou = intersection / max(union, 1)
    containment = intersection / max(min(left_count, right_count), 1)
    return left_count, right_count, intersection, iou, containment


class UnionFind:
    def __init__(self, size: int):
        self.parent = list(range(size))

    def find(self, index: int) -> int:
        while self.parent[index] != index:
            self.parent[index] = self.parent[self.parent[index]]
            index = self.parent[index]
        return index

    def union(self, left: int, right: int) -> None:
        left_root, right_root = self.find(left), self.find(right)
        if left_root != right_root:
            self.parent[max(left_root, right_root)] = min(left_root, right_root)


def reconciliation_groups(
    proposals: list[Proposal], args: argparse.Namespace
) -> tuple[list[list[int]], list[dict[str, object]]]:
    union_find = UnionFind(len(proposals))
    rows: list[dict[str, object]] = []
    for left_index in range(len(proposals)):
        for right_index in range(left_index + 1, len(proposals)):
            left, right = proposals[left_index], proposals[right_index]
            left_count, right_count, intersection, iou, containment = evidence_pair_metrics(left, right)
            flagged = bool(
                args.reconciliation_enabled
                and iou >= args.reconciliation_min_evidence_iou
                and containment >= args.reconciliation_min_evidence_containment
            )
            if flagged:
                union_find.union(left_index, right_index)
            if intersection > 0 or flagged:
                rows.append({
                    "left_name": left.candidate.name,
                    "right_name": right.candidate.name,
                    "left_evidence_voxels": left_count,
                    "right_evidence_voxels": right_count,
                    "intersection_voxels": intersection,
                    "evidence_iou": iou,
                    "evidence_containment": containment,
                    "merge_candidate": int(flagged),
                    "applied": int(flagged and args.reconciliation_apply),
                })
    grouped: dict[int, list[int]] = {}
    for index in range(len(proposals)):
        grouped.setdefault(union_find.find(index), []).append(index)
    return [grouped[key] for key in sorted(grouped)], rows


def assign_ownership(
    proposals: list[Proposal],
    groups: list[list[int]],
    apply_reconciliation: bool,
    shape: tuple[int, int, int],
) -> tuple[np.ndarray, np.ndarray, list[dict[str, object]]]:
    best_score = np.full(shape, np.inf, dtype=np.float32)
    labels = np.zeros(shape, dtype=np.uint16)
    body_labels = np.zeros(shape, dtype=np.uint16)
    instance_rows: list[dict[str, object]] = []
    effective_groups = groups if apply_reconciliation else [[index] for index in range(len(proposals))]
    for label_id, member_indices in enumerate(effective_groups, start=1):
        group_roi = union_rois([
            proposals[index].segmentation_roi for index in member_indices
        ])
        group_mask = np.zeros(group_roi.shape, dtype=bool)
        group_score = np.full(group_roi.shape, np.inf, dtype=np.float32)
        for index in member_indices:
            proposal = proposals[index]
            target = relative_slices(group_roi, proposal.segmentation_roi)
            group_mask[target] |= proposal.union
            # A member's normalized ellipsoid radius is meaningful only where
            # that member actually proposed a voxel. Otherwise a small score
            # outside its mask could incorrectly influence another member's
            # union when reconciliation combines them into one group.
            np.minimum(
                group_score[target],
                proposal.score,
                out=group_score[target],
                where=proposal.union,
            )

        global_best = best_score[group_roi.slices]
        global_labels = labels[group_roi.slices]
        global_body_labels = body_labels[group_roi.slices]
        take = group_mask & (group_score < global_best)
        # Stable label order wins exact ties, making output byte deterministic.
        global_labels[take] = label_id
        global_body_labels[take] = label_id
        global_best[take] = group_score[take]
        members = [proposals[index].candidate.name for index in member_indices]
        representative = proposals[member_indices[-1]].candidate
        instance_rows.append({
            "label_id": label_id,
            "representative_name": representative.name,
            "source_names": "|".join(members),
            "source_indices": "|".join(str(proposals[index].candidate.source_index) for index in member_indices),
            "source_count": len(member_indices),
            "candidate_axial_seed_fallback_used": int(any(
                proposals[index].candidate_axial_seed_fallback_used
                for index in member_indices
            )),
            "candidate_axial_seed_normal_fraction": "|".join(
                f"{proposals[index].candidate_axial_seed_normal_fraction:g}"
                for index in member_indices
            ),
            "candidate_axial_seed_fallback_fraction": "|".join(
                f"{proposals[index].candidate_axial_seed_fallback_fraction:g}"
                for index in member_indices
            ),
            "candidate_axial_seed_applied_fraction": "|".join(
                f"{proposals[index].candidate_axial_seed_applied_fraction:g}"
                for index in member_indices
            ),
        })
    # An earlier instance may lose contested voxels to a later lower-score
    # instance. Metrics are measured only after every competition is complete.
    for row in instance_rows:
        row["owned_voxels"] = int(np.count_nonzero(labels == int(row["label_id"])))
    return labels, body_labels, instance_rows


def write_csv(path: Path, rows: list[dict[str, object]], fields: list[str] | None = None) -> None:
    if fields is None:
        fields = list(rows[0]) if rows else ["empty"]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def write_reconciled_csv(
    path: Path,
    fieldnames: list[str],
    proposals: list[Proposal],
    groups: list[list[int]],
) -> None:
    rows: list[dict[str, str]] = []
    for member_indices in groups:
        # Keeping the last member matches the frame-28 manual correction while
        # avoiding any geometry synthesis disguised as a detector output.
        representative = proposals[member_indices[-1]].candidate
        rows.append(dict(representative.row))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_continuous_bound_v3_sidecar(
    path: Path,
    proposals: list[Proposal],
    groups: list[list[int]],
    apply_reconciliation: bool,
    args: argparse.Namespace,
) -> None:
    """Save compact pre-bound evidence for the display-only continuous mesh.

    The scientific label TIFF contains the hard evidence/PCA intersection, so
    it cannot recover the two continuous operands needed to remove artificial
    planar caps. This optional numeric sidecar stores each sparse evidence ROI
    and the original rotated PCA geometry without pickle or full-frame masks.
    """

    if not proposals:
        raise ValueError("FineShape V3 sidecar requires at least one proposal")
    effective_groups = (
        groups if apply_reconciliation else [[index] for index in range(len(proposals))]
    )
    rois = np.asarray(
        [
            [
                proposal.evidence_roi.z0,
                proposal.evidence_roi.z1,
                proposal.evidence_roi.y0,
                proposal.evidence_roi.y1,
                proposal.evidence_roi.x0,
                proposal.evidence_roi.x1,
            ]
            for proposal in proposals
        ],
        dtype=np.int32,
    )
    evidence_shapes = np.asarray(
        [proposal.evidence.shape for proposal in proposals],
        dtype=np.int32,
    )
    packed_parts = [
        np.packbits(
            np.asarray(proposal.evidence, dtype=np.uint8).reshape(-1),
            bitorder="big",
        )
        for proposal in proposals
    ]
    evidence_offsets = np.zeros(len(packed_parts) + 1, dtype=np.int64)
    evidence_offsets[1:] = np.cumsum(
        [part.size for part in packed_parts],
        dtype=np.int64,
    )
    evidence_packed = np.concatenate(packed_parts).astype(np.uint8, copy=False)
    geometry = np.asarray(
        [
            [
                proposal.candidate.x,
                proposal.candidate.y,
                proposal.candidate.z,
                proposal.candidate.radius_a,
                proposal.candidate.radius_b,
                proposal.candidate.radius_c,
                proposal.candidate.theta_x,
                proposal.candidate.theta_y,
                proposal.candidate.theta_z,
            ]
            for proposal in proposals
        ],
        dtype=np.float64,
    )
    group_label_ids = np.arange(1, len(effective_groups) + 1, dtype=np.int32)
    group_offsets = np.zeros(len(effective_groups) + 1, dtype=np.int64)
    group_offsets[1:] = np.cumsum(
        [len(group) for group in effective_groups],
        dtype=np.int64,
    )
    group_source_positions = np.asarray(
        [index for group in effective_groups for index in group],
        dtype=np.int32,
    )
    # Version 1 is the first fixed V3 sidecar protocol. Every array is numeric
    # so Studio can always load it with allow_pickle=False and validate bounds.
    np.savez_compressed(
        path,
        format_version=np.asarray(1, dtype=np.int32),
        rois=rois,
        evidence_shapes=evidence_shapes,
        evidence_offsets=evidence_offsets,
        evidence_packed=evidence_packed,
        geometry=geometry,
        group_label_ids=group_label_ids,
        group_offsets=group_offsets,
        group_source_positions=group_source_positions,
        z_scale=np.asarray(args.z_scale, dtype=np.float64),
        upper_bound_scale=np.asarray(args.upper_bound_scale, dtype=np.float64),
    )


def main() -> None:
    args = parse_args()
    validate_args(args)
    raw = core.read_tiff(args.raw)
    fieldnames, candidates = read_candidates(args.cell_csv)
    contrast = core.local_contrast(raw, args.signal_sigma, args.background_sigma)
    positive = contrast[contrast > 0.0]
    if positive.size == 0:
        raise RuntimeError("Local contrast volume has no positive values")
    high_threshold = float(np.percentile(positive, args.high_percentile))
    low_threshold = float(np.percentile(positive, args.low_percentile))
    high = contrast >= high_threshold
    low = contrast >= low_threshold

    proposals: list[Proposal] = []
    failures: list[dict[str, object]] = []
    for candidate in candidates:
        try:
            proposals.append(build_proposal(raw, contrast, low, high, candidate, args))
        except Exception as exc:
            failures.append({
                "source_index": candidate.source_index,
                "name": candidate.name,
                "error": str(exc),
            })
    if not proposals:
        raise RuntimeError("Every multi-instance FineShape candidate failed")
    if failures:
        # Candidate loss is never silent. The current scientific contract keeps
        # the detector list complete, so a failed proposal aborts rather than
        # presenting an incomplete label volume as a successful segmentation.
        raise RuntimeError(f"{len(failures)} candidates failed: {failures}")

    groups, pair_rows = reconciliation_groups(proposals, args)
    apply_reconciliation = bool(args.reconciliation_enabled and args.reconciliation_apply)
    labels, body_labels, instance_rows = assign_ownership(
        proposals, groups, apply_reconciliation, raw.shape
    )
    if any(int(row["owned_voxels"]) <= 0 for row in instance_rows):
        raise RuntimeError("Competitive ownership left at least one final instance empty")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    core.write_tiff(args.output_dir / "instance_labels.tif", labels)
    core.write_tiff(args.output_dir / "body_instance_labels.tif", body_labels)
    core.write_tiff(
        args.output_dir / "protrusion_instance_labels.tif",
        np.zeros(raw.shape, dtype=np.uint16),
    )
    core.write_tiff(
        args.output_dir / "union_mask.tif",
        (labels > 0).astype(np.uint8) * 255,
    )
    core.write_tiff(
        args.output_dir / "local_contrast.tif",
        np.round(contrast * 65535.0).astype(np.uint16),
    )
    write_csv(args.output_dir / "instance_map.csv", instance_rows)
    write_csv(args.output_dir / "instance_metrics.csv", instance_rows)
    write_csv(
        args.output_dir / "reconciliation_pairs.csv",
        pair_rows,
        fields=[
            "left_name", "right_name", "left_evidence_voxels", "right_evidence_voxels",
            "intersection_voxels", "evidence_iou", "evidence_containment",
            "merge_candidate", "applied",
        ],
    )
    if apply_reconciliation:
        write_reconciled_csv(
            args.output_dir / "reconciled_cells.csv",
            fieldnames,
            proposals,
            groups,
        )
        provenance_rows = [row for row in instance_rows if int(row["source_count"]) > 1]
        write_csv(args.output_dir / "reconciliation_provenance.csv", provenance_rows)
    if args.surface_continuous_bound_v3_sidecar_enabled:
        # This file is only a source for a derived display/export mesh. The
        # integer labels, detector CSV and competitive ownership stay unchanged.
        write_continuous_bound_v3_sidecar(
            args.output_dir / "instance_surface_sources_v3.npz",
            proposals,
            groups,
            apply_reconciliation,
            args,
        )

    with (args.output_dir / "summary.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["key", "value"])
        writer.writerows((
            ("algorithm", "cell_lumen_multi_instance_fine_shape_v1"),
            ("source", args.raw),
            ("source_candidates", len(candidates)),
            ("successful_proposals", len(proposals)),
            ("output_instances", len(instance_rows)),
            ("model_z_scale", args.z_scale),
            ("voxel_size_z", args.voxel_size_z),
            ("voxel_size_y", args.voxel_size_y),
            ("voxel_size_x", args.voxel_size_x),
            ("high_threshold", high_threshold),
            ("low_threshold", low_threshold),
            ("body_voxels", int(np.count_nonzero(body_labels))),
            ("protrusion_voxels", 0),
            ("union_voxels", int(np.count_nonzero(labels))),
            ("reconciliation_enabled", int(args.reconciliation_enabled)),
            ("reconciliation_apply", int(apply_reconciliation)),
            ("reconciliation_groups", sum(1 for group in groups if len(group) > 1)),
            ("candidate_axial_seed_fallback_enabled", int(
                args.candidate_axial_seed_fallback_enabled
            )),
            ("candidate_axial_seed_normal_fraction",
                args.center_body_min_axial_evidence_fraction),
            ("candidate_axial_seed_fallback_fraction",
                args.candidate_axial_seed_fallback_fraction),
            ("candidate_axial_seed_fallback_used_count", sum(
                int(proposal.candidate_axial_seed_fallback_used)
                for proposal in proposals
            )),
            ("surface_continuous_bound_v3_sidecar_enabled", int(
                args.surface_continuous_bound_v3_sidecar_enabled
            )),
            # V1 intentionally exports measured bodies only. Record that fact
            # in the scientific sidecar so an empty protrusion volume cannot be
            # misread later as a failed attempt to model A549-like appendages.
            ("protrusion_growth_enabled", 0),
        ))

    ratio = args.voxel_size_z / max(0.5 * (args.voxel_size_x + args.voxel_size_y), 1.0e-12)
    print("Cell Lumen multi-instance FineShape V1 completed", flush=True)
    print(
        f"Candidates={len(candidates)}, output instances={len(instance_rows)}, "
        f"owned voxels={int(np.count_nonzero(labels))}",
        flush=True,
    )
    print(
        f"Model z scale={args.z_scale:g}; acquisition z/xy ratio={ratio:g}; "
        f"difference={abs(ratio - args.z_scale):g}",
        flush=True,
    )
    print(f"FineShape output: {args.output_dir / 'instance_labels.tif'}", flush=True)


if __name__ == "__main__":
    main()
