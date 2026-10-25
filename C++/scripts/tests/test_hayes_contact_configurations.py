import unittest
import numpy as np
from hayes_tracking.assignment import body_conflict
from hayes_tracking.contact_configurations import solve_contact_graph, ContactInfeasibleError


def body(center, tensor=None):
    return dict(center_xyz=center,shape_matrix=(np.eye(3) if tensor is None else np.asarray(tensor)).tolist())


def births(count):
    return [dict(parent_index=None,variants=[i],kind='birth',cost=0.) for i in range(count)]


class ContactConfigurationTests(unittest.TestCase):
    def test_rejects_cross_region_intersection_missed_by_centers(self):
        cells=[body([0.,0.,0.],np.diag([9.,.25,.25])),
               body([1.,1.,0.],np.diag([.25,9.,.25])),body([10.,1.,0.])]
        self.assertFalse(body_conflict(cells[0],cells[1]))
        regions=[dict(options=[dict(variants=[0],energy=0.)]),
                 dict(options=[dict(variants=[1],energy=0.),dict(variants=[2],energy=2.)])]
        chosen,events,report=solve_contact_graph(0,cells,regions,births(3))
        self.assertEqual({i for c in chosen for i in c['variants']},{0,2})
        self.assertEqual(len(events),2)
        self.assertEqual(report['configuration_pair_cuts'],1)
        self.assertTrue(report['no_resolved_solid_intersections'])

    def test_internal_overlap_excludes_option_not_individual_child(self):
        cells=[body([0.,0.,0.]),body([1.5,0.,0.]),body([3.,0.,0.])]
        regions=[dict(options=[dict(variants=[0,1],energy=0.),dict(variants=[0,2],energy=1.)])]
        chosen,events,report=solve_contact_graph(0,cells,regions,births(3))
        self.assertEqual(chosen[0]['variants'],[0,2])
        self.assertEqual(len(events),2)
        self.assertEqual(report['excluded_configurations'],1)

    def test_tangent_bodies_are_allowed_and_division_stays_paired(self):
        cells=[body([0.,0.,0.]),body([2.,0.,0.])]
        regions=[dict(options=[dict(variants=[0,1],energy=0.)])]
        events=[dict(parent_index=0,variants=[0,1],kind='division',cost=0.),
                dict(parent_index=0,variants=[],kind='disappearance',cost=10.)]+births(2)
        chosen,selected,report=solve_contact_graph(1,cells,regions,events)
        self.assertEqual(len(selected),1)
        self.assertEqual(selected[0]['kind'],'division')
        self.assertEqual(selected[0]['variants'],[0,1])
        self.assertEqual(report['configuration_pair_cuts'],0)
        self.assertEqual(len(report['contacts_within_numerical_tolerance']),1)

    def test_infeasibility_is_explicit_and_does_not_drop_a_body(self):
        cells=[body([0.,0.,0.]),body([1.,0.,0.])]
        regions=[dict(options=[dict(variants=[i],energy=0.)]) for i in range(2)]
        with self.assertRaises(ContactInfeasibleError) as caught:
            solve_contact_graph(0,cells,regions,births(2))
        self.assertEqual(caught.exception.report['solver_status'],2)
        self.assertEqual(caught.exception.report['conflicts'][0]['regions'],[0,1])

    def test_malformed_division_and_parent_roles_are_rejected(self):
        cells=[body([float(3*i),0.,0.]) for i in range(3)]
        regions=[dict(options=[dict(variants=[0,1,2],energy=0.)])]
        malformed=[dict(parent_index=0,variants=ids,kind='division',cost=0.) for ids in ([0],[0,1,2])]
        malformed += [dict(parent_index=0,variants=[0],kind='birth',cost=0.),
                      dict(parent_index=None,variants=[0],kind='continuation',cost=0.),
                      dict(parent_index=0,variants=[0,1],kind='continuation',cost=0.)]
        for event in malformed:
            with self.subTest(event=event), self.assertRaises(ValueError):
                solve_contact_graph(1,cells,regions,[event]+births(3))

    def test_common_affine_units_do_not_change_choice(self):
        a=np.array([[1.,.3,0.],[0.,2.,.1],[.2,0.,4.]])
        cells=[body([0.,0.,0.]),body([1.5,0.,0.]),body([3.,0.,0.])]
        regions=[dict(options=[dict(variants=[0],energy=0.)]),
                 dict(options=[dict(variants=[1],energy=0.),dict(variants=[2],energy=2.)])]
        transformed=[body((a@c['center_xyz']+[10.,20.,30.]).tolist(),a@c['shape_matrix']@a.T) for c in cells]
        for candidate in (cells,transformed):
            chosen,_,_=solve_contact_graph(0,candidate,regions,births(3))
            self.assertEqual({i for c in chosen for i in c['variants']},{0,2})


if __name__=='__main__':unittest.main()
