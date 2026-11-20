"""Capture existing contact continuity tests as native differential fixtures."""
import argparse
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import unittest

import numpy as np
import yaml


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--scripts',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    sys.path.insert(0,str(a.scripts))
    from hayes_tracking import scene_contact as contact
    test_path=a.scripts/'tests/test_scene_contact.py'
    spec=importlib.util.spec_from_file_location('original_contact_tests',test_path)
    tests=importlib.util.module_from_spec(spec);sys.modules[spec.name]=tests;spec.loader.exec_module(tests)
    records=[];seen=set();active=['extra_numeric_boundaries']

    def emit(request,expected):
        encoded=json.dumps(request,sort_keys=True,allow_nan=True)
        if encoded in seen:return
        seen.add(encoded)
        name=f'{len(records):03d}_'+active[0]
        folder=a.output/name;folder.mkdir()
        try:
            text=json.dumps(request,ensure_ascii=True,allow_nan=False,indent=2)+'\n'
            path=folder/'request.json'
        except ValueError:
            text=yaml.safe_dump(request,sort_keys=False);path=folder/'request.yaml'
        path.write_text(text)
        ep=folder/'expected.json';ep.write_text(json.dumps(expected,ensure_ascii=True,allow_nan=False,indent=2)+'\n')
        records.append(dict(name=name,request=str(path),expected=str(ep),operation=request['operation'],
                            request_sha256=sha(path),expected_sha256=sha(ep)))

    original_contact=tests.contact_scene_choice
    def captured_contact(scenes,evidence,structural,history,*,competing=False):
        request=copy.deepcopy(dict(operation='contact',scenes=scenes,evidence=evidence,
                                   structural=structural,history=history,competing=competing))
        winner,audit=original_contact(scenes,evidence,structural,history,competing=competing)
        emit(request,dict(status='evaluated',winner=winner,audit=audit))
        return winner,audit
    original_independent=tests.is_independent_continuation_scene
    def captured_independent(scene):
        result=original_independent(scene)
        emit(copy.deepcopy(dict(operation='independent',scene=scene)),dict(status='evaluated',value=result))
        return result
    tests.contact_scene_choice=captured_contact
    tests.is_independent_continuation_scene=captured_independent
    selected=[
        'test_shared_observation_consumes_one_token_for_two_known_identities',
        'test_shared_observation_rejects_duplicate_ownership_or_unrelated_group',
        'test_empty_source_without_explicit_joint_observation_is_not_observed',
        'test_detector_fragment_merge_is_one_identity_continuation',
        'test_positive_history_and_current_targets_override_worse_image_rank',
        'test_reviewed_distinct_initialization_survives_zero_valley',
        'test_unestablished_oversplit_is_not_protected',
        'test_incomplete_or_conflicting_history_is_not_protected',
        'test_same_reviewed_identity_twice_is_not_two_cells',
        'test_disappeared_target_has_zero_model_amplitude',
        'test_zero_in_one_cross_validation_fold_rejects_that_plan',
        'test_missing_cross_validation_fit_is_not_support',
        'test_missing_or_failed_model_never_overrides_identity',
        'test_duplicate_model_does_not_satisfy_six_models',
        'test_tied_identity_and_competing_component_stay_unresolved',
        'test_invalid_coefficients_are_not_positive_evidence',
        'test_geometry_alias_uses_actual_representative_model',
        'test_zero_motion_seed_cannot_freeze_geometry_against_all_models',
        'test_partial_or_unsupported_geometric_winner_cannot_eliminate_supported_seed',
        'test_finite_coefficients_with_overflowing_total_are_rejected',
        'test_other_parent_or_two_body_division_is_not_contact_repair',
    ]
    for name in selected:
        active[0]=name.removeprefix('test_')
        result=unittest.TestResult();tests.ContactSceneTests(name).run(result)
        assert result.wasSuccessful(),(name,result.errors,result.failures)
    eps=float(np.finfo(float).eps)
    for label,value in [('at',2*eps),('above',float(np.nextafter(2*eps,np.inf)))]:
        active[0]='positive_amplitude_'+label
        weights=[value,1.]
        emit(dict(operation='positive_bodies',weights=weights,bodies=2,perbody=1),
             dict(status='evaluated',value=contact._positive_bodies(weights,2,1)))
    for label,value in [('at',16*eps),('above',float(np.nextafter(16*eps,np.inf)))]:
        active[0]='structural_tie_'+label
        scenes,evidence,prior,history=tests.fixture();prior['stay']=0.;prior['swap']=value
        captured_contact(scenes,evidence,prior,history)
    receipt=dict(status='reference_ready_native_not_run',requests=len(records),
        sources=[dict(path=str(p),sha256=sha(p)) for p in
                 (test_path,a.scripts/'hayes_tracking/scene_contact.py',a.scripts/'hayes_tracking/scene_evidence.py')],
        existing_unittests_replayed=len(selected),extra_numeric_boundary_requests=4,fixtures=records,
        scope='Captured original finite unit scenarios plus four strict boundary cases; no images, inference, GT, solver, or random generation.')
    (a.output/'receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:receipt[k] for k in ('status','requests','existing_unittests_replayed','extra_numeric_boundary_requests')}))


if __name__=='__main__':main()
