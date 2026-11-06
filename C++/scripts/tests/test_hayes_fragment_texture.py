"""Regression checks for provisional labels near a fixed source of fluorescence."""
from copy import deepcopy

import numpy as np
import pytest

from hayes_joint.fragment_texture import _bracketed_observations, _source_trial, annotate_fixed_fragments


def _observation(frame, accepted):
    return dict(frame=frame, cell_id='moving', anchor='fixed', accepted=accepted, fixed_gain=3.,
                fixed_se=1., relative_additional=.1, relative_se=.1, reference_max=.05)


def _edge(frame):
    return dict(from_frame=frame, to_frame=frame+1, from_cell_id='moving',
                to_cell_id='moving', kind='continuation')


@pytest.mark.parametrize('missing_edge,additional,expected', [(False,.1,True), (True,.1,False), (False,.4,False)])
def test_only_bridge_connected_interval_with_compatible_images(missing_edge, additional, expected):
    rows = [_observation(frame, frame in (1, 3)) for frame in range(1,5)]
    rows[1]['relative_additional'] = additional
    edges = [_edge(1), _edge(2), _edge(3)]
    if missing_edge:
        edges.pop(1)
    _bracketed_observations(rows, edges)
    assert rows[1]['accepted'] is expected
    assert rows[3]['accepted'] is False


def test_dividing_track_does_not_get_reclassified():
    frames = []
    for f in range(1,6):
        if f < 4:
            cell = dict(cell_id='anchor', cellLabels=['Abnormal Spheroid'],
                        abnormal_review={'model':'persistent fixed patch'})
        else:
            cell = dict(cell_id='moving', abnormal_fragment_review={'proposed_same_source':True,
                        'candidates':[{'anchor':'anchor'}]})
        frames.append(dict(frame=f, cells=[cell]))
    lineage = dict(frames=frames, edges=[dict(kind='division',from_cell_id='moving',to_cell_id='sister')])
    original = deepcopy(lineage)
    result, evidence = annotate_fixed_fragments(lineage, {}, None, corroborate=True)
    assert result == lineage == original and evidence == []


def test_raw_voxels_separate_a_recurring_source_from_a_superimposed_cell():
    z,y,x = np.indices((10,12,14))
    xyz = np.column_stack((x.ravel(),y.ravel(),z.ravel()))
    fixed = np.exp(-((x-3)**2+(y-4)**2+(z-4)**2)/6)
    normal = np.exp(-((x-9)**2+(y-6)**2+(z-5)**2)/10).ravel()
    volumes = {i:(5+i)*fixed+9*i for i in (1,2,3,4)}
    def evidence(observed):
        return _source_trial((xyz,observed,normal),sorted(volumes),volumes,np.ones(3))
    alone = evidence(fixed.ravel()*12)
    together = evidence(fixed.ravel()*12+normal*10)
    assert alone['fixed_gain'] > alone['fixed_se']
    assert together['additional_gain'] > together['additional_se']
    assert together['relative_additional'] > .99
