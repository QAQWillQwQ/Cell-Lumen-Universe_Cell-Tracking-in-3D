"""Capture existing identity tests with exact callback inputs and outputs.

The callback controls are test-only. Production requires actual Domain.score.
"""
import argparse,copy,hashlib,importlib,json,sys,unittest
from pathlib import Path
from unittest.mock import patch

def main():
    p=argparse.ArgumentParser();p.add_argument('--scripts',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    sys.path[:0]=[str(a.scripts),str(a.scripts/'tests')]
    original=importlib.import_module('test_scene_identity');shared=importlib.import_module('test_scene_shared_identity')
    from hayes_tracking.scene_identity import review_fixed_geometry_identities as reference
    a.output.mkdir(parents=True,exist_ok=False);records=[];testname=[''];serial=[0]
    def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    def capture(scenes,outside,parents,candidates,settings,score,**kw):
        q=copy.deepcopy(dict(scenes=scenes,outside=outside,parents=parents,candidates=candidates,settings=settings,competition_requires_review=kw.get('competition_requires_review',False),shared_identity_evidence=kw.get('shared_identity_evidence')));calls=[]
        def wrapped(pi,sources,cells):
            row=copy.deepcopy(dict(parent_index=pi,source_indices=sources,cells=cells))
            try:
                terms,domain=score(pi,sources,cells);row.update(terms=copy.deepcopy(terms),domain=copy.deepcopy(domain),after_cells=copy.deepcopy(cells));calls.append(row);return terms,domain
            except Exception as exc:row['error']=dict(type=type(exc).__name__,reason=str(exc));calls.append(row);raise
        try:
            replacement,generated,audit=reference(scenes,outside,parents,candidates,settings,wrapped,**kw)
            result=dict(replacement=replacement,generated=generated,audit=audit,score_calls=len(calls));error=None
        except Exception as exc:
            result=dict(error_type=type(exc).__name__,reason=str(exc),score_calls=len(calls));error=exc
        q['score_calls']=calls;name=testname[0]+'_'+str(serial[0]);serial[0]+=1
        request=a.output/(name+'.request.json');expected=a.output/(name+'.expected.json');request.write_text(json.dumps(q,allow_nan=False)+'\n');expected.write_text(json.dumps(dict(status='evaluated',result=result),allow_nan=False)+'\n');records.append(dict(name=name,request=str(request),expected=str(expected),request_sha256=sha(request),expected_sha256=sha(expected)))
        if error is not None:raise error
        return replacement,generated,audit
    total_tests=0
    with patch.object(original,'review_fixed_geometry_identities',capture):
        for cls in [original.FixedGeometryIdentityTests,shared.SharedFixedTests]:
            for method in unittest.defaultTestLoader.getTestCaseNames(cls):
                testname[0]=cls.__name__+'_'+method;test=cls(method);outcome=unittest.TestResult();test.run(outcome);assert outcome.wasSuccessful(),(outcome.errors,outcome.failures);total_tests+=1
    receipt=dict(fixtures=records,total=len(records),existing_test_methods=total_tests,reference_sources={str(a.scripts/f):sha(a.scripts/f) for f in ['hayes_tracking/scene_identity.py','tests/test_scene_identity.py','tests/test_scene_shared_identity.py']},scope='Exact policy and callback contracts recorded by executing existing tests with their real Python Domain scoring; C++ replay uses these callback records, not a production scoring substitute.')
    (a.output/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(dict(total=len(records),test_methods=total_tests)))
if __name__=='__main__':main()
