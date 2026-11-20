"""Capture existing volume review tests including their cache and error paths."""
import argparse,copy,hashlib,importlib,json,sys,unittest
from pathlib import Path
from unittest.mock import patch

def untimed(audit):
    value=copy.deepcopy(audit)
    if 'seconds' in value:
        assert value.pop('seconds')>=0
    for row in value.get('reviews',[]):
        if 'seconds' in row:assert row.pop('seconds')>=0
    return value

def main():
    p=argparse.ArgumentParser();p.add_argument('--scripts',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();sys.path[:0]=[str(a.scripts),str(a.scripts/'tests')]
    testmod=importlib.import_module('test_volume_sanity_review');module=testmod.module
    review=module.review_volume_sanity;collect=module.collect_volume_triggers;link=module.link_actual_scene_repairs;digest=module._image_digest
    a.output.mkdir(parents=True,exist_ok=False);records=[];calls=[];answers=[];depth=[0];cache_ids={};cache_refs=[]
    def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    def capture_review(image,parents,chosen,settings,spacing,compare,**kw):
        q=copy.deepcopy(dict(operation='review',parents=parents,chosen=chosen,settings=settings,spacing=spacing,phase=kw['phase'],related=kw.get('related_scene_review')));events=[]
        actual_cache=kw.get('cache');identity=(id(actual_cache),id(compare)) if actual_cache is not None else ('fresh',len(calls));cache_refs.extend([actual_cache,compare])
        q['cache_id']=cache_ids.setdefault(identity,str(len(cache_ids)))
        def hash_image(img):
            value=digest(img);events.append(dict(kind='digest',result=value));return value
        def compare_image(*args,**kwargs):
            row=dict(kind='compare',query=copy.deepcopy(dict(plans=args[1],neighbors=args[2],options=kwargs)))
            try:value=compare(*args,**kwargs)
            except Exception as exc:row.update(error_type=type(exc).__name__,reason=str(exc));events.append(row);raise
            row['result']=copy.deepcopy(value);events.append(row);return value
        # Our wrapper identity stays stable for the caller's function so the
        # reference cache's callback id remains semantically unchanged.
        wrapper=wrappers.setdefault(id(compare),compare_image)
        # Wrapper closure events must point at the current call, not first call.
        state[id(compare)]=(compare,events)
        def stable(*args,**kwargs):
            fn,current=state[id(compare)];row=dict(kind='compare',query=copy.deepcopy(dict(plans=args[1],neighbors=args[2],options=kwargs)))
            try:value=fn(*args,**kwargs)
            except Exception as exc:row.update(error_type=type(exc).__name__,reason=str(exc));current.append(row);raise
            row['result']=copy.deepcopy(value);current.append(row);return value
        if id(compare) not in stable_wrappers:stable_wrappers[id(compare)]=stable
        error=None;depth[0]+=1
        try:
            with patch.object(module,'_image_digest',hash_image):value=review(image,parents,chosen,settings,spacing,stable_wrappers[id(compare)],**kw)
            expected=dict(audit=untimed(value),event_calls=len(events))
        except Exception as exc:
            error=exc;expected=dict(error_type=type(exc).__name__,event_calls=len(events))
            if isinstance(exc,module.VolumeReviewFailure):expected['audit']=untimed(exc.audit)
        finally:depth[0]-=1
        q['events']=events;calls.append(q);answers.append(expected)
        if error:raise error
        return value
    def capture_collect(parents,chosen,settings,spacing):
        if depth[0]:return collect(parents,chosen,settings,spacing)
        q=copy.deepcopy(dict(operation='collect',parents=parents,chosen=chosen,settings=settings,spacing=spacing));error=None
        try:value=collect(parents,chosen,settings,spacing);expected=dict(flags=value)
        except Exception as exc:error=exc;expected=dict(error_type=type(exc).__name__)
        calls.append(q);answers.append(expected)
        if error:raise error
        return value
    def capture_link(audit,scene_review,final_chosen):
        result=link(audit,scene_review,final_chosen);calls.append(copy.deepcopy(dict(operation='link',audit=untimed(audit),scene_review=scene_review,final_chosen=final_chosen)));answers.append(dict(audit=untimed(result)));return result
    wrappers={};stable_wrappers={};state={}
    with patch.object(module,'review_volume_sanity',capture_review),patch.object(module,'collect_volume_triggers',capture_collect),patch.object(module,'link_actual_scene_repairs',capture_link):
        methods=unittest.defaultTestLoader.getTestCaseNames(testmod.VolumeSanityTests)
        for name in methods:
            calls.clear();answers.clear();cache_ids.clear();cache_refs.clear();wrappers.clear();stable_wrappers.clear();state.clear()
            case=testmod.VolumeSanityTests(name);result=unittest.TestResult();case.run(result);assert result.wasSuccessful(),(result.errors,result.failures)
            request=a.output/(name+'.request.json');expected=a.output/(name+'.expected.json');request.write_text(json.dumps(dict(calls=calls),allow_nan=False)+'\n');expected.write_text(json.dumps(dict(status='evaluated',result=answers),allow_nan=False)+'\n');records.append(dict(name=name,request=str(request),expected=str(expected),call_count=len(calls),request_sha256=sha(request),expected_sha256=sha(expected)))
    (a.output/'receipt.json').write_text(json.dumps(dict(fixtures=records,total=len(records),calls=sum(r['call_count'] for r in records),reference_sources={str(a.scripts/f):sha(a.scripts/f) for f in ['hayes_tracking/volume_sanity_review.py','tests/test_volume_sanity_review.py']}),indent=2)+'\n');print(json.dumps(dict(total=len(records),calls=sum(r['call_count'] for r in records))))
if __name__=='__main__':main()
