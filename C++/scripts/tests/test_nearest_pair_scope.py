import unittest
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import hayes_hierarchy_runtime as rt
from hayes_tracking import scene_tracking as mod


class PairScopeTests(unittest.TestCase):
    def test_fast_continuation_and_single_source_internal_pair_survive(self):
        seeds = [
            ("continuation", [0], ["near"]),
            ("continuation", [1], ["fast"]),
            ("division", [0, 1], ["a", "b"]),
            ("merge_correction", [0, 1], ["ab"]),
            ("division", [1], ["internal_a", "internal_b"]),
            ("merge_correction", [0, 1, 2], ["abc"]),
        ]
        keep, removed = mod.nearest_pair_seed_scope(seeds, [0], "physical_support")
        self.assertEqual(keep, [0, 1, 4])
        self.assertEqual([r["seed_index"] for r in removed], [2, 3, 5])
        self.assertEqual(seeds[1], ("continuation", [1], ["fast"]))

    def test_two_physical_candidates_still_allow_real_division(self):
        seeds = [("division", [3, 4], ["a", "b"]), ("merge_correction", [3, 4], ["ab"])]
        self.assertEqual(
            mod.nearest_pair_seed_scope(seeds, [3, 4], "physical_support"), ([0, 1], [])
        )

    def test_runtime_keeps_roi_and_fast_singletons_but_filters_all_seed_families(self):
        parents = [
            rt.geometry("cell_00001", [10.0, 10.0, 10.0], np.eye(3) * 4),
            rt.geometry("cell_00002", [40.0, 10.0, 10.0], np.eye(3) * 4),
        ]
        candidates = [
            rt.geometry("d0", [11.0, 10.0, 10.0], np.eye(3) * 4),
            rt.geometry("d1", [22.0, 10.0, 10.0], np.eye(3) * 4),
            rt.geometry("d2", [41.0, 10.0, 10.0], np.eye(3) * 4),
        ]
        captured = []
        domains = []
        events = []

        def domain(volume, parent, nearby, settings, spacing):
            domains.append((parent["cell_id"], nearby))
            return SimpleNamespace()

        def extras(rt, volume, parent, candidates, allowed, domain, spacing, trace, frame):
            return (
                [
                    ("division", [1], [candidates[1], candidates[1]]),
                    ("merge_correction", [0, 1], [candidates[0]]),
                ]
                if parent["cell_id"] == "cell_00001"
                else []
            )

        def solver(parents, candidates, options, *args):
            captured.extend(options)
            return [options[0]], {}

        settings = dict(
            search_radius_multiplier=2.5,
            birth_cost=0.6,
            disappearance_cost=1.05,
            unobserved_penalty=0.5,
            nearest_supplement_pair_scope="physical_support",
        )
        trace = SimpleNamespace(emit=lambda **event: events.append(event))
        with patch.object(rt, "Domain", side_effect=domain), patch.object(
            rt,
            "pull",
            side_effect=lambda domain, seed, *args: (seed, dict(total=1.0, residual=1.0)),
        ), patch.object(rt, "solve_assignment", side_effect=solver), patch.object(
            rt, "progress"
        ), patch(
            "hayes_tracking.hierarchy.extra_seeds", side_effect=extras
        ):
            mod.track_frame(
                rt, np.zeros((24, 24, 48)), parents, candidates, 2, trace, settings, np.ones(3), 3
            )
        first = [o for o in captured if o["parent_index"] == 0]
        self.assertTrue(
            any(o["kind"] == "continuation" and o["source_indices"] == [1] for o in first)
        )
        self.assertTrue(any(o["kind"] == "division" and o["source_indices"] == [1] for o in first))
        self.assertFalse(any(len(o["source_indices"]) > 1 for o in first))
        self.assertIn(candidates[1], domains[0][1])
        scope = next(
            e for e in events if e["kind"] == "nearest_pair_scope" and e["cell_id"] == "cell_00001"
        )
        self.assertEqual(scope["physical_indices"], [0])
        self.assertEqual(scope["supplemented_indices"], [1])
        self.assertEqual(scope["excluded_seed_count"], 3)
        self.assertEqual(scope["excluded_source_combination_count"], 1)
        self.assertEqual([e["seed_index"] for e in scope["excluded_seeds"]], [4, 5, 7])
        self.assertIn("f0002_cell_00001_0006_division", [h["hypothesis_id"] for h in first])

    def test_provenance_describes_actual_compound_scope(self):
        legacy = mod.proposal_coverage({})
        restricted = mod.proposal_coverage(dict(nearest_supplement_pair_scope="physical_support"))
        self.assertEqual(legacy["nearest_supplement_pair_scope"], "all_sources")
        self.assertEqual(
            restricted["compound_sources"],
            "sources whose full 3D bodies intersect the original physical search sphere",
        )
        self.assertEqual(legacy["correspondence"], restricted["correspondence"])
        self.assertEqual(
            legacy["single_source_internal_split"], restricted["single_source_internal_split"]
        )
        with self.assertRaises(ValueError):
            mod.proposal_coverage(dict(nearest_supplement_pair_scope="wrong"))

    def test_physical_support_preserves_outside_center_and_rotated_body(self):
        p = rt.geometry("p", [0.0, 0.0, 0.0], np.eye(3))
        angle = np.pi / 4
        rotation = np.array(
            [[np.cos(angle), -np.sin(angle), 0], [np.sin(angle), np.cos(angle), 0], [0, 0, 1.0]]
        )
        body = rt.geometry(
            "outside", [2.1, 2.1, 0.0], rotation @ np.diag([4.0, 0.25, 0.25]) @ rotation.T
        )
        keep, records = mod.physical_support_sources(p, [body], [0], 1.5, np.ones(3))
        self.assertEqual(keep, [0])
        self.assertGreater(np.linalg.norm(body["center_xyz"]), 1.5)
        self.assertEqual(records[0]["contact"]["relation"], "intersecting")

    def test_physical_spacing_and_tangent_boundary(self):
        p = rt.geometry("p", [0.0, 0.0, 0.0], np.eye(3))
        body = rt.geometry("touch", [0.0, 0.0, 1.5], np.diag([1.0, 1.0, 0.25]))
        keep, records = mod.physical_support_sources(p, [body], [0], 4.0, [1.0, 1.0, 4.0])
        self.assertEqual(keep, [0])
        self.assertEqual(records[0]["contact"]["relation"], "contact_within_numerical_tolerance")
        body["center_xyz"] = [0.0, 0.0, 1.5001]
        self.assertEqual(mod.physical_support_sources(p, [body], [0], 4.0, [1.0, 1.0, 4.0])[0], [])
        with self.assertRaises(ValueError):
            mod.physical_support_sources(p, [body], [0], 4.0, [1.0, 0.0, 4.0])

    def test_legacy_scope_and_invalid_policy(self):
        seeds = [("division", [2, 7], ["a", "b"])]
        self.assertEqual(mod.nearest_pair_seed_scope(seeds, [], "all_sources"), ([0], []))
        with self.assertRaises(ValueError):
            mod.nearest_pair_seed_scope([], [], "silent_fallback")


if __name__ == "__main__":
    unittest.main()
