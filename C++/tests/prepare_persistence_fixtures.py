"""Capture original continuity policies and isolated historical traversal.

Recorded basin return values are for the separate traversal test executable,
never an image-evidence replacement exposed by the production CLI.
"""
import argparse
import copy
import hashlib
import importlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import yaml


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--scripts',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    sys.path[:0]=[str(a.scripts),str(a.scripts/'tests')]
    from hayes_tracking import scene_persistence as runtime
    from hayes_tracking.scene_component import _support
    from hayes_joint import physical_evidence
    main_tests=importlib.import_module('test_scene_persistence')
    semantic_tests=importlib.import_module('test_scene_persistence_semantics')
    birth_tests=importlib.import_module('test_scene_birth_endpoint')
    records={'decisions':[],'traversal':[]};seen={'decisions':set(),'traversal':set()}
    active=['extra_contract'];test_count=0

    def emit(group,request,expected):
        serial=json.dumps(request,sort_keys=True,allow_nan=True)
        if serial in seen[group]:return
        seen[group].add(serial)
        name=f'{len(records[group]):03d}_'+active[0]
        folder=a.output/group/name;folder.mkdir(parents=True)
        try:
            text=json.dumps(request,ensure_ascii=True,allow_nan=False,indent=2)+'\n';rp=folder/'request.json'
        except ValueError:
            text=yaml.safe_dump(request,sort_keys=False);rp=folder/'request.yaml'
        rp.write_text(text)
        ep=folder/'expected.json';ep.write_text(json.dumps(expected,ensure_ascii=True,allow_nan=False,indent=2)+'\n')
        records[group].append(dict(name=name,request=str(rp),expected=str(ep),
            request_sha256=sha(rp),expected_sha256=sha(ep),operation=request['operation']))

    def choice(scenes,evidence,structural,history,*,competing=False):
        request=copy.deepcopy(dict(operation='persistent',scenes=scenes,evidence=evidence,
            structural=structural,history=history,competing=competing))
        winner,audit=runtime.persistent_scene_choice(scenes,evidence,structural,history,competing=competing)
        emit('decisions',request,dict(status='evaluated',winner=winner,audit=audit))
        if history.get('observed_division_endpoint_used'):
            for name,scene in scenes.items():
                if runtime.is_independent_continuation_scene(scene):
                    count=sum(len(o['cells']) for o in scene)
                    emit('decisions',dict(operation='body_support',evidence=copy.deepcopy(evidence),name=name,count=count),
                         dict(status='evaluated',value=_support(evidence,name,count)))
        return winner,audit

    def traversal(lineage,frame,parents,indices,spacing,image_loader,*,observed_division_endpoints=False):
        request=copy.deepcopy(dict(operation='traversal_test',lineage=lineage,frame=frame,
            parents=parents,indices=indices,spacing=spacing,observed_division_endpoints=observed_division_endpoints))
        current_frame=[None];calls=[];witnesses=[];old_saddle=physical_evidence._saddle
        def loader(f):
            current_frame[0]=f
            return image_loader(f)
        def basin(image,cells,physical_spacing):
            value=old_saddle(image,cells,physical_spacing)
            record=copy.deepcopy(dict(frame=current_frame[0],cells=cells,spacing=physical_spacing.tolist()))
            calls.append(record);witnesses.append(dict(record,value=float(value)))
            return value
        with patch.object(physical_evidence,'_saddle',side_effect=basin):
            audit=runtime.historical_basin_separation(lineage,frame,parents,indices,spacing,loader,
                observed_division_endpoints=observed_division_endpoints)
        request['test_callback_witnesses']=witnesses
        emit('traversal',request,dict(status='evaluated',audit=audit,calls=calls))
        return audit

    for module in (main_tests,semantic_tests,birth_tests):
        module.persistent_scene_choice=choice
        if hasattr(module,'historical_basin_separation'):module.historical_basin_separation=traversal
    classes=[main_tests.PersistenceTests,semantic_tests.PersistenceSemanticsTests,birth_tests.BirthEndpointTests]
    for cls in classes:
        for name in unittest.defaultTestLoader.getTestCaseNames(cls):
            # The native C++ API is statically boolean. Production CLI rejects
            # malformed boolean input separately; this is not a traversal case.
            if name=='test_explicit_boolean_only':continue
            active[0]=cls.__name__+'_'+name.removeprefix('test_')
            result=unittest.TestResult();cls(name).run(result)
            assert result.wasSuccessful(),(name,result.errors,result.failures)
            test_count+=1

    for kind in ('duplicate_frame','duplicate_identity','duplicate_incoming'):
        active[0]=kind
        lineage,parents=main_tests.PersistenceTests().history()
        if kind=='duplicate_frame':lineage['frames'].append(copy.deepcopy(lineage['frames'][0]))
        elif kind=='duplicate_identity':lineage['frames'][0]['cells'].append(copy.deepcopy(lineage['frames'][0]['cells'][0]))
        else:lineage['edges'].append(copy.deepcopy(lineage['edges'][0]))
        with patch.object(physical_evidence,'_saddle',side_effect=AssertionError('Invalid ledger must not read pixels')):
            outcome=traversal(lineage,2,parents,[0,1],[1,1,1],lambda f:None)
        assert not outcome['complete']

    sources=[a.scripts/'hayes_tracking/scene_persistence.py',a.scripts/'hayes_tracking/scene_component.py']
    sources += [a.scripts/'tests'/name for name in ('test_scene_persistence.py','test_scene_persistence_semantics.py','test_scene_birth_endpoint.py')]
    for group in records:
        receipt=dict(status='reference_ready_native_not_run',requests=len(records[group]),
            fixtures=records[group],existing_unittests_replayed=test_count,additional_ledger_cases=3,
            sources=[dict(path=str(source),sha256=sha(source)) for source in sources],
            scope=('Pure policy comparisons; no images or solver.' if group=='decisions' else
                'Isolated traversal test callbacks captured from existing Python tests. Frame, real observed bodies, geometry and spacing must match each callback; no fake basin value is exposed in production CLI.'))
        (a.output/group/'receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status='reference_ready_native_not_run',existing_tests=test_count,
                         decision_requests=len(records['decisions']),traversal_requests=len(records['traversal']))))


if __name__=='__main__':main()
