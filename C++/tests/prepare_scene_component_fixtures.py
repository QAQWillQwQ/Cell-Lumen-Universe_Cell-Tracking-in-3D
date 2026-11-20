"""Record original component tests, including exact solver query and response."""
import argparse,copy,hashlib,importlib,json,sys,unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

def main():
    p=argparse.ArgumentParser();p.add_argument('--scripts',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();sys.path[:0]=[str(a.scripts),str(a.scripts/'tests')]
    modules=[importlib.import_module(n) for n in ['test_scene_component','test_scene_component_scope']]
    from hayes_tracking import scene_component as implementation
    from hayes_tracking.assignment import solve_options
    reference=implementation.review_components;a.output.mkdir(parents=True,exist_ok=False);records=[];testname=[''];serial=[0]
    def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    def capture(image,parents,candidates,options,chosen,settings,spacing,compare,history,**kw):
        q=copy.deepcopy(dict(parents=parents,candidates=candidates,options=options,chosen=chosen,settings=settings,protected_hypotheses=list(kw.get('protected_hypotheses',[])),history_available=history is not None));events=[]
        def wrap(kind,fn):
            def call(*args,**kwargs):
                if kind=='history':query=dict(indices=list(args[0]))
                elif kind=='compare':query=dict(plans=copy.deepcopy(args[1]),neighbors=copy.deepcopy(args[2]),options=copy.deepcopy(kwargs))
                else:query=dict(parents=copy.deepcopy(args[0]),candidates=copy.deepcopy(args[1]),options=copy.deepcopy(args[2]),seconds=args[3])
                row=dict(kind=kind,query=query)
                try:result=fn(*args,**kwargs);row['result']=copy.deepcopy(result);events.append(row);return result
                except Exception as exc:row['error']=dict(type=type(exc).__name__,reason=str(exc));events.append(row);raise
            return call if fn is not None else None
        callkw=dict(kw);callkw['solve']=wrap('solve',kw.get('solve',solve_options))
        try:
            selected,audit=reference(image,parents,candidates,options,chosen,settings,spacing,wrap('compare',compare),wrap('history',history),**callkw)
            saved=copy.deepcopy(audit);assert saved.pop('seconds')>=0
            for proposal in saved['proposals']:assert proposal.pop('seconds')>=0
            result=dict(chosen=selected,audit=saved,event_calls=len(events));error=None
        except (RuntimeError,ValueError) as exc:result=dict(error_type=type(exc).__name__,reason=str(exc),event_calls=len(events));error=exc
        q['events']=events;name=testname[0]+'_'+str(serial[0]);serial[0]+=1;request=a.output/(name+'.request.json');expected=a.output/(name+'.expected.json');request.write_text(json.dumps(q,allow_nan=False)+'\n');expected.write_text(json.dumps(dict(status='evaluated',result=result),allow_nan=False)+'\n');records.append(dict(name=name,request=str(request),expected=str(expected),request_sha256=sha(request),expected_sha256=sha(expected)))
        if error:raise error
        return selected,audit
    methods_count=0
    with ExitStack() as stack:
        stack.enter_context(patch.object(implementation,'review_components',capture))
        for module in modules:stack.enter_context(patch.object(module,'review_components',capture))
        for module,clsname in zip(modules,['ComponentTests','ComponentScopeTests']):
            cls=getattr(module,clsname)
            for method in unittest.defaultTestLoader.getTestCaseNames(cls):
                testname[0]=clsname+'_'+method;test=cls(method);result=unittest.TestResult();test.run(result);assert result.wasSuccessful(),(result.errors,result.failures);methods_count+=1
    (a.output/'receipt.json').write_text(json.dumps(dict(fixtures=records,total=len(records),existing_test_methods=methods_count,reference_sources={str(a.scripts/f):sha(a.scripts/f) for f in ['hayes_tracking/scene_component.py','tests/test_scene_component.py','tests/test_scene_component_scope.py']},scope='Existing original tests executed real SciPy solver except intentional failure injection; captured callback records isolate exact native orchestration decisions. Only wall-clock top/proposal seconds excluded after checking nonnegative.'),indent=2)+'\n');print(json.dumps(dict(total=len(records),test_methods=methods_count)))
if __name__=='__main__':main()
