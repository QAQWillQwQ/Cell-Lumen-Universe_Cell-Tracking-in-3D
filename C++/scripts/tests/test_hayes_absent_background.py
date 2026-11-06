"""Review evidence must not become deletion, lineage edits, or biological truth."""
from copy import deepcopy
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pytest

import hayes_joint.absent_background as review


MANIFEST = dict(coordinate_system=dict(spacing_xyz=[1., 1., 1.]),
                settings=dict(roi_extent_multiplier=1.5))


def _body(key, center=(10., 14., 8.), radius=5., labels=None):
    return dict(cell_id=key, center_xyz=list(center),
                shape_matrix=(np.eye(3)*radius**2).tolist(), parent_id=None,
                cellLabels=[] if labels is None else labels)


def _pixel_fixture(extra_foreground=False):
    z, y, x = np.indices((18, 30, 44))
    fixed = (np.exp(-((x-7)**2/3 + (y-15)**2/13 + (z-8)**2/6)) +
             .7*np.exp(-((x-12)**2/4 + (y-12)**2/5 + (z-7)**2/3)))
    reference = np.exp(-((x-32)**2+(y-14)**2+(z-8)**2)/18)
    foreground = np.exp(-((x-10)**2+(y-14)**2+(z-8)**2)/50)
    frames, volumes = [], {}
    for frame in range(1, 11):
        cells = [_body('parent' if frame < 6 else 'child', (32., 14., 8.), 3.)]
        if frame == 4:
            cells.append(_body('target', labels=['keep me']))
        frames.append(dict(frame=frame, cells=cells))
        volumes[frame] = 10 + 25*reference + (12+frame)*fixed
        if frame == 4 and extra_foreground:
            volumes[frame] += 50*foreground
    lineage = dict(frames=frames, edges=[dict(kind='division',
                   from_cell_id='parent', to_cell_id='child', from_frame=5, to_frame=6)])
    return lineage, volumes


def test_raw_3d_background_and_superimposed_real_body_compete():
    lineage, volumes = _pixel_fixture()
    before = deepcopy(lineage)
    result, report = review.annotate_absent_background(lineage, MANIFEST, volumes)
    assert lineage == before
    assert report['eligible_observations'] == report['scored'] == 1
    assert report['new_labels'] == [dict(frame=4, cell_id='target')]
    target = result['frames'][3]['cells'][-1]
    assert target['cellLabels'] == ['keep me', 'Abnormal Spheroid']
    assert target['spatial_background_review']['status'] == 'needs_review_not_biological_confirmation'
    assert result['edges'] == before['edges']
    for old_frame, new_frame in zip(before['frames'], result['frames']):
        assert len(old_frame['cells']) == len(new_frame['cells'])
        for old, new in zip(old_frame['cells'], new_frame['cells']):
            assert {k:v for k,v in new.items() if k not in ('cellLabels', 'spatial_background_review')} == {
                k:v for k,v in old.items() if k != 'cellLabels'}

    lineage, volumes = _pixel_fixture(extra_foreground=True)
    result, report = review.annotate_absent_background(lineage, MANIFEST, volumes)
    assert report['scored'] == 1 and not report['new_labels']
    assert result['frames'] == lineage['frames']
    evidence = report['trials'][0]
    assert evidence['additional_gain'] > evidence['additional_se']
    assert evidence['relative_additional'] > evidence['reference_max']


def _stub_score(monkeypatch, preferred=False):
    monkeypatch.setattr(review, '_normal_reference', lambda *a, **k: np.ones((3,3,3)))
    monkeypatch.setattr(review, '_target_voxels', lambda *a: object())
    monkeypatch.setattr(review, '_source_trial', lambda target, refs, *a: dict(
        fixed_gain=2. if preferred else -1., fixed_se=.1, additional_gain=0.,
        additional_se=.1, relative_additional=0., relative_se=.1,
        reference_max=.1, reference_frames=list(refs)))


def test_references_exclude_track_lifetime_and_occupied_locations(monkeypatch):
    _stub_score(monkeypatch)
    frames = [dict(frame=f, cells=[]) for f in range(1,9)]
    frames[2]['cells'] = [_body('target')]
    frames[3]['cells'] = [_body('target')]
    frames[4]['cells'] = [_body('overlapping')]
    frames[5]['cells'] = [_body('flagged', labels=['Abnormal Spheroid'])]
    # Known predicted division family is excluded from review, but still blocks
    # a reference when it occupies target space.
    lineage = dict(frames=frames, edges=[dict(kind='division',
                   from_cell_id='overlapping', to_cell_id='elsewhere')])
    _, report = review.annotate_absent_background(lineage, MANIFEST, {f:None for f in range(1,9)})
    targets = [row for row in report['trials'] if row['cell_id']=='target']
    assert len(targets) == 2
    assert all(row['reference_frames'] == [1,2,6,7,8] for row in targets)
    assert report['eligible_tracks'] == 2
    assert report['eligible_observations'] == len(report['trials']) == 3
    assert report['protected_division_family_tracks'] == 1


@pytest.mark.parametrize('budget,expected', [(3,[2,3,5]),(7,[1,2,3,5,6,7,8]),
                                           (None,[1,2,3,5,6,7,8,9,10])])
def test_reference_budget_never_truncates_observations(monkeypatch, budget, expected):
    _stub_score(monkeypatch)
    lineage = dict(frames=[dict(frame=f, cells=[_body('target')] if f==4 else [])
                          for f in range(1,11)], edges=[])
    result, report = review.annotate_absent_background(lineage, MANIFEST, {4:None},
                                                      max_reference_frames=budget)
    assert report['eligible_observations'] == report['scored'] == 1
    assert report['trials'][0]['reference_frames'] == expected
    assert report['trials'][0]['available_reference_count'] == 9
    assert result['frames'] == lineage['frames']


def test_insufficient_references_keep_every_label_and_record(monkeypatch):
    _stub_score(monkeypatch, preferred=True)
    # Three frames exist, but a target observed in f1 has only two independent
    # references. It must not get marked, nor lose an old manual label.
    lineage = dict(frames=[dict(frame=1, cells=[_body('a'),_body('b', (30.,14.,8.),
                   labels=['Abnormal Spheroid','manual'])]), dict(frame=2,cells=[]),
                   dict(frame=3,cells=[])], edges=[])
    result, report = review.annotate_absent_background(lineage, MANIFEST, {})
    assert result['frames'] == lineage['frames']
    assert report['eligible_observations'] == report['unscored'] == 2
    assert report['scored'] == 0 and report['new_labels'] == []
    assert all(row['status']=='insufficient_independent_reference' for row in report['trials'])


@pytest.mark.parametrize('support', ['no_template','no_voxels','failed_fit'])
def test_missing_image_evidence_never_relabels(monkeypatch, support):
    _stub_score(monkeypatch, preferred=True)
    if support=='no_template':
        monkeypatch.setattr(review, '_normal_reference', lambda *a, **k: None)
    elif support=='no_voxels':
        monkeypatch.setattr(review, '_target_voxels', lambda *a: None)
    else:
        monkeypatch.setattr(review, '_source_trial', lambda *a: None)
    lineage = dict(frames=[dict(frame=f,cells=[_body('a',labels=['Abnormal Spheroid'])]
                               if f==1 else []) for f in range(1,5)], edges=[])
    result, report = review.annotate_absent_background(lineage, MANIFEST, {1:None})
    assert result['frames'] == lineage['frames']
    assert report['unscored'] == 1 and report['new_labels'] == []


def test_old_labels_never_cleared_when_fixed_texture_loses(monkeypatch):
    _stub_score(monkeypatch, preferred=False)
    lineage = dict(frames=[dict(frame=f,cells=[_body('a',labels=['Abnormal Spheroid','manual'])]
                               if f==1 else []) for f in range(1,5)], edges=[])
    result, report = review.annotate_absent_background(lineage, MANIFEST, {1:None})
    assert report['scored'] == 1 and not report['new_labels']
    assert result['frames'] == lineage['frames']


def test_no_eligible_tracks_need_no_images():
    lineage = dict(frames=[dict(frame=1,cells=[_body('a')])],
                   edges=[dict(kind='division',from_cell_id='a',to_cell_id='b')])
    result, report = review.annotate_absent_background(lineage, {}, None)
    assert result == lineage and result is not lineage
    assert report['eligible_tracks'] == report['scored'] == report['unscored'] == 0


@pytest.mark.parametrize('budget', [0,1,2,True,3.5])
def test_invalid_reference_budget_is_explicit(budget):
    with pytest.raises(ValueError):
        review.annotate_absent_background({}, {}, None, max_reference_frames=budget)
