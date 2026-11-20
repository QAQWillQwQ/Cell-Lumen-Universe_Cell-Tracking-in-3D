"""Capture shared pass callbacks from its existing end-to-end policy tests."""
import argparse,copy,hashlib,importlib,json,sys,unittest
from pathlib import Path
from unittest.mock import patch

def main():
    p=argparse.ArgumentParser();p.add_argument('--scripts',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();sys.path[:0]=[str(a.scripts),str(a.scripts/'tests')]
    module=importlib.import_module('test_scene_shared_identity_pass')
    from hayes_tracking.scene_shared_identity import review_shared_fixed_identities as reference
    a.output.mkdir(parents=True,exist_ok=False);records=[];testname=[''];serial=[0]
    def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    def capture(image,parents,candidates,chosen,settings,spacing,compare,history,score,**kw):
        q=copy.deepcopy(dict(parents=parents,candidates=candidates,chosen=chosen,settings=settings,protected_hypotheses=list(kw.get('protected_hypotheses',[])),history_available=history is not None,score_available=score is not None,ancestral_available=kw.get('ancestral_separation') is not None));events=[]
        def wrap(kind,fn):
            def call(*args,**kwargs):
                if kind in ('history','ancestral'):query=dict(indices=list(args[0]))
                elif kind=='compare':query=dict(plans=copy.deepcopy(args[1]),neighbors=copy.deepcopy(args[2]),options=copy.deepcopy(kwargs))
                else:query=dict(parent_index=args[0],source_indices=list(args[1]),cells=copy.deepcopy(args[2]))
                row=dict(kind=kind,query=query);result=fn(*args,**kwargs);row['result']=copy.deepcopy(result);events.append(row);return result
            return call if fn is not None else None
        call_kw=dict(kw)
        if q['ancestral_available']:call_kw['ancestral_separation']=wrap('ancestral',kw['ancestral_separation'])
        try:
            selected,generated,audit=reference(image,parents,candidates,chosen,settings,spacing,wrap('compare',compare),wrap('history',history),wrap('score',score),**call_kw)
            saved=copy.deepcopy(audit);seconds=saved.pop('seconds');assert seconds>=0
            result=dict(chosen=selected,generated=generated,audit=saved,event_calls=len(events));error=None
        except (RuntimeError,ValueError) as exc:result=dict(error_type=type(exc).__name__,reason=str(exc),event_calls=len(events));error=exc
        q['events']=events;name=testname[0]+'_'+str(serial[0]);serial[0]+=1;request=a.output/(name+'.request.json');expected=a.output/(name+'.expected.json');request.write_text(json.dumps(q,allow_nan=False)+'\n');expected.write_text(json.dumps(dict(status='evaluated',result=result),allow_nan=False)+'\n');records.append(dict(name=name,request=str(request),expected=str(expected),request_sha256=sha(request),expected_sha256=sha(expected)))
        if error:raise error
        return selected,generated,audit
    with patch.object(module,'review_shared_fixed_identities',capture):
        methods=unittest.defaultTestLoader.getTestCaseNames(module.SharedPassTests)
        for method in methods:
            testname[0]=method;test=module.SharedPassTests(method);result=unittest.TestResult();test.run(result);assert result.wasSuccessful(),(result.errors,result.failures)
    (a.output/'receipt.json').write_text(json.dumps(dict(fixtures=records,total=len(records),existing_test_methods=len(methods),reference_sources={str(a.scripts/f):sha(a.scripts/f) for f in ['hayes_tracking/scene_shared_identity.py','tests/test_scene_shared_identity_pass.py']},scope='Real Python Domain callback outputs replayed only by native test driver; compare/history query order and full scientific audit exact. Wall clock seconds only validated finite and nonnegative, then omitted.'),indent=2)+'\n');print(json.dumps(dict(total=len(records),test_methods=len(methods))))
if __name__=='__main__':main()
