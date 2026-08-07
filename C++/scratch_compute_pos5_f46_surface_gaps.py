import csv
import json
import math
from pathlib import Path

import numpy as np
from scipy.optimize import minimize


CSV_PATH = Path("config/Dr.Pavac's Datasets/Pos5/Human_pos5/46_24cells_pos5_5splits.csv")


def rotation(row):
    tx, ty, tz = (float(row[key]) for key in ("theta_x", "theta_y", "theta_z"))
    cx, sx = math.cos(tx), math.sin(tx)
    cy, sy = math.cos(ty), math.sin(ty)
    cz, sz = math.cos(tz), math.sin(tz)
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]], dtype=float)
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]], dtype=float)
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]], dtype=float)
    return rz @ ry @ rx


def load_cells():
    cells = []
    with CSV_PATH.open(newline="") as handle:
        for row in csv.DictReader(handle):
            center = np.array([float(row["x"]), float(row["y"]), float(row["z"])])
            radii = np.array([float(row["aRadius"]), float(row["bRadius"]), float(row["cRadius"])])
            rot = rotation(row)
            inverse_shape = rot @ np.diag(1.0 / np.square(radii)) @ rot.T
            cells.append({"name": row["name"], "center": center, "radii": radii, "q": inverse_shape})
    return cells


def surface_gap(a, b):
    direction = b["center"] - a["center"]
    direction /= np.linalg.norm(direction)

    def support(cell, world_direction):
        rot_inverse = np.linalg.inv(cell["q"])
        return rot_inverse @ world_direction / math.sqrt(world_direction @ rot_inverse @ world_direction)

    pa = a["center"] + support(a, direction)
    pb = b["center"] + support(b, -direction)
    initial = np.concatenate([pa, pb])

    def objective(values):
        delta = values[:3] - values[3:]
        return float(delta @ delta)

    constraints = [
        {"type": "ineq", "fun": lambda values, cell=a: 1.0 - float((values[:3] - cell["center"]) @ cell["q"] @ (values[:3] - cell["center"]))},
        {"type": "ineq", "fun": lambda values, cell=b: 1.0 - float((values[3:] - cell["center"]) @ cell["q"] @ (values[3:] - cell["center"]))},
    ]
    result = minimize(
        objective,
        initial,
        method="SLSQP",
        constraints=constraints,
        options={"ftol": 1e-12, "maxiter": 1000},
    )
    if not result.success:
        return float(np.linalg.norm(pa - pb)), False
    return math.sqrt(max(0.0, result.fun)), True


cells = load_cells()
pairs = []
for left_index, left in enumerate(cells):
    for right in cells[left_index + 1:]:
        gap, exact = surface_gap(left, right)
        center_distance = float(np.linalg.norm(right["center"] - left["center"]))
        pairs.append({
            "left": left["name"],
            "right": right["name"],
            "surface_gap": gap,
            "exact": exact,
            "center_distance": center_distance,
            "left_radii": left["radii"].tolist(),
            "right_radii": right["radii"].tolist(),
        })
pairs.sort(key=lambda item: (item["surface_gap"], item["center_distance"], item["left"], item["right"]))
print(json.dumps(pairs[:20], indent=2))
