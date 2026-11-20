"""Resume an automatic prefix with exact saved pull reuse and explicit overrides."""
from pathlib import Path
from collections import Counter
from copy import deepcopy
import json,shutil,re,time
import numpy as np

def install(scene, rt, args, source, overrides):
    source=Path(source); output=args.output
    stamp,_=scene.input_stamp(args)
    old_stamp=json.loads((source/'scene_review_inputs.json').read_text())
    compatible=dict(stamp,end=old_stamp['end'])
    if old_stamp != compatible or not args.start < args.end <= old_stamp['end']:
        raise ValueError('Recovery base source stamp differs')
    original_observe=scene.observe_pull
    cache={}; used=set(); rois={}; sequence=0; counts=Counter()
    old_lineage=json.loads((source/'lineage.json').read_text())
    saved=json.loads((source/'manifest.json').read_text())
    frames=[f['frame'] for f in old_lineage['frames']]
    if frames!=list(range(args.start,frames[-1]+1)):
        raise ValueError('Saved prefix is not contiguous')
    resume_frame=frames[-1]+1
    if args.end < resume_frame:raise ValueError('Requested endpoint precedes recovery frame')
    # Retained reviews keep original stamps; fresh reviews use the shorter run stamp.
    # All original frame/hash/selection checks remain intact.
    import inspect
    code=inspect.getsource(scene.verify_scene_review_evidence)
    needle="review.get('source_stamp') != stamp"
    if code.count(needle)!=1:raise ValueError('Unexpected scene verification implementation')
    code=code.replace(needle,"review.get('source_stamp') != (recovery_old_stamp if frame < recovery_first_frame else stamp)")
    namespace=dict(scene.__dict__,recovery_old_stamp=old_stamp,recovery_first_frame=resume_frame)
    exec(compile(code,__file__,'exec'),namespace)
    scene.verify_scene_review_evidence=namespace['verify_scene_review_evidence']
    receipt=dict(schema='automatic_recovery_v1',source=str(source),resume_frame=resume_frame,
        original_lineage_sha256=rt.sha(source/'lineage.json'),original_manifest_sha256=rt.sha(source/'manifest.json'),
        original_events_sha256=rt.sha(source/'events.jsonl'),runtime_overrides=overrides,
        base_source_stamp_meaning='Frozen base implementation only; effective execution also includes explicitly hashed recovery overrides.',
        historical_frames=frames,requested_end=args.end,original_end=old_stamp['end'],gt_access=False)
    def pull(original,domain,seed,trace,frame,parent,hid,settings):
        if frame==resume_frame and hid in cache:
            record=cache[hid]
            def canonical(o):return json.dumps(o,sort_keys=True,default=lambda v:v.tolist(),allow_nan=False)
            if (record['cell_id']!=parent['cell_id'] or canonical(record['previous'])!=canonical(seed)
                    or canonical(rois[hid])!=canonical(domain.description)
                    or record['status']!='complete' or record['terms'].get('exact_full_roi') is not True
                    or record['accepted']!=record['proposed']):
                raise ValueError('Saved pull cannot be replayed exactly: '+hid)
            used.add(hid)
            event={k:deepcopy(v) for k,v in record.items() if k!='seq'}
            event['reused_from_verified_original']=True
            if not hasattr(trace,'pull_summaries'):trace.pull_summaries={}
            trace.pull_summaries.setdefault(frame,{})[hid]=event
            return deepcopy(record['accepted']),deepcopy(record['terms'])
        return original_observe(original,domain,seed,trace,frame,parent,hid,settings)
    scene.observe_pull=pull
    def resume_run(a):
        nonlocal sequence
        if (output/'manifest.json').exists():raise ValueError('Use a new recovery output')
        # Every native observation is bound to its raw image, detector output and log.
        for item in saved['frames']:
            if rt.sha(item['image_path'])!=item['image_sha256']:raise ValueError('Raw image changed')
            for path_key,hash_key in [('detections_path','detection_sha256'),('native_csv','native_csv_sha256'),('native_log','native_log_sha256')]:
                src=source/item[path_key]
                if rt.sha(src)!=item[hash_key]:raise ValueError('Native evidence changed: '+str(src))
                dest=output/item[path_key];dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(src,dest)
        # Completed review receipts retain their original exact source stamps.
        for directory in ['scene_reviews','perturbation_effect']:
            shutil.copytree(source/directory,output/directory)
        for decision in old_lineage['decisions']:
            compact=decision['solver']['scene_review'];p=output/compact['evidence_path']
            if rt.sha(p)!=compact['evidence_sha256']:raise ValueError('Historical review receipt changed')
        shutil.copyfile(source/'events.jsonl',output/'events.jsonl')
        if rt.sha(output/'events.jsonl')!=receipt['original_events_sha256']:raise ValueError('Trace copy changed')
        with (source/'events.jsonl').open() as stream:
            for line in stream:
                event=json.loads(line);sequence=max(sequence,event['seq']+1);counts[event['kind']]+=1
                if args.trace_level=='decisions' and event['kind']=='pull_summary':
                    counts['perturb']+=event.get('attempt_counts',{}).get('attempted',0)
                if event.get('frame')==resume_frame:
                    if event['kind']=='hypothesis' and 'roi' in event:rois[event['hypothesis_id']]=event['roi']
                    if event['kind']=='pull_summary':
                        if event.get('status')!='complete':raise ValueError('Partial pull cannot be reused')
                        cache[event['hypothesis_id']]=event
        receipt['cached_pulls']=len(cache)
        rt.write_json(output/'recovery_receipt.json',receipt)
        print(json.dumps(dict(stage='recovery_preflight',resume_frame=resume_frame,cached_pulls=len(cache))),flush=True)
        lineage=deepcopy(old_lineage);manifest=deepcopy(saved)
        manifest.pop('error',None);manifest['status']='running';manifest['recovery']=receipt
        manifest['end']=args.end;manifest['frames']=[item for item in manifest['frames'] if item['frame']<=args.end]
        rt.write_json(output/'manifest.json',manifest);rt.write_json(output/'lineage.json',lineage)
        trace=rt.Trace.__new__(rt.Trace)
        trace.level=a.trace_level;trace.path=output/'events.jsonl';trace.stream=trace.path.open('a')
        trace.seq=sequence;trace.counts=counts
        serial=1+max(int(m.group(1)) for f in lineage['frames'] for c in f['cells']
                     if (m:=re.fullmatch(r'cell_(\d+)',c['cell_id'])))
        settings=manifest['settings'];spacing=np.asarray(manifest['coordinate_system']['spacing_xyz'])
        try:
            for item in manifest['frames']:
                frame=item['frame']
                if frame<resume_frame:continue
                rt.check_cancelled()
                volume=rt.tifffile.imread(item['image_path'])
                if not np.all(np.isfinite(volume)):raise ValueError('Nonfinite raw image')
                candidates=json.loads((output/item['detections_path']).read_text())['cells']
                cells,edges,serial,decision=rt.track_frame(volume,lineage['frames'][-1]['cells'],candidates,
                    frame,trace,settings,spacing,serial)
                if frame==resume_frame and used!=set(cache):raise ValueError('Not every original completed pull was reused')
                lineage['frames'].append(dict(frame=frame,cells=cells));lineage['edges'].extend(edges);lineage['decisions'].append(decision)
                rt.write_json(output/'lineage.json',lineage)
                rt.write_json(output/'recovery_checkpoint.json',dict(frame=frame,next_id=serial,
                    lineage_sha256=rt.sha(output/'lineage.json'),event_offset=trace.stream.tell(),event_seq=trace.seq))
                print(json.dumps(dict(stage='tracking_committed',frame=frame,cells=len(cells))),flush=True)
            trace.close()
            if lineage['frames'][:len(frames)]!=old_lineage['frames']:raise ValueError('Historical frame changed')
            manifest.update(status='complete',completed_unix=time.time(),event_count=trace.seq,
                events_sha256=rt.sha(output/'events.jsonl'),lineage_sha256=rt.sha(output/'lineage.json'),
                executed_event_counts=dict(trace.counts))
            rt.write_json(output/'manifest.json',manifest)
            rt.write_json(output/'prediction_seal.json',dict(schema=rt.SCHEMA,gt_reads=0,recovery=receipt,
                manifest_sha256=rt.sha(output/'manifest.json'),events_sha256=manifest['events_sha256'],
                lineage_sha256=manifest['lineage_sha256'],created_unix=time.time()))
        finally:
            if not trace.stream.closed:trace.close()
    rt.run=resume_run
    return receipt
