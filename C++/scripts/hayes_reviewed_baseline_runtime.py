"""Run the pinned brightness and hierarchy tracker from one explicit reviewed frame.

Frame checkpoints and immutable event shards allow restart without repeating
completed inference. No future annotation is available to this worker.
"""
import argparse,copy,json,gzip,os,signal,subprocess,sys,time,shutil
from pathlib import Path
import numpy as np,tifffile,yaml
import hayes_hierarchy_runtime as rt
from hayes_temporal_runtime import retry_io,canonical,digest_bytes
from hayes_tracking.assignment import solve_assignment as budgeted_assignment

def write(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);rt.write_json(path,value)

def run(args):
    if not np.isfinite(args.solver_seconds) or args.solver_seconds <= 0:
        raise ValueError('Solver time budget must be positive and finite')
    _,section,resources=rt.load_config(args.config)
    rt.solve_assignment=lambda parents,candidates,hypotheses,birth,death: budgeted_assignment(parents,candidates,hypotheses,birth,death,seconds=args.solver_seconds)
    seed=json.loads(args.seed.read_text());start=int(seed['frame'])
    paths=retry_io(lambda:rt.discover_frames(args.input_dir,start,args.end))
    out=args.output;out.mkdir(parents=True,exist_ok=True)
    spacing=np.asarray(section['spacing_xyz'],float);settings=section['optimization']
    stamp=dict(config_sha256=rt.sha(args.config),seed_sha256=rt.sha(args.seed),
               runner_sha256=rt.sha(__file__),solver_seconds=args.solver_seconds,start=start,end=args.end,
               input_directory=str(args.input_dir.resolve()),
               resources={k:dict(path=str(v),sha256=rt.sha(v)) for k,v in resources.items()})
    stamp_path=out/'run_inputs.json'
    if stamp_path.exists() and json.loads(stamp_path.read_text())!=stamp:
        old=json.loads(stamp_path.read_text())
        allowed={'solver_seconds'}
        if (not args.resume_budget_only or args.solver_seconds <= old.get('solver_seconds',120.)
                or any(old.get(k)!=stamp.get(k) for k in (set(old)|set(stamp))-allowed)):
            raise ValueError('Run inputs changed beyond the explicitly allowed solver budget continuation')
        history=out/'resume_provenance';history.mkdir(exist_ok=True)
        evidence=dict(old_inputs=old,new_inputs=stamp,existing_checkpoints={p.name:rt.sha(p) for p in sorted((out/'checkpoints').glob('*.json'))},
                      rationale='Only wall time budget increases; same candidate costs, objective and geometric constraints.',created=time.time())
        write(history/f'budget_resume_{int(time.time())}.json',evidence)
    write(stamp_path,stamp)
    manifest=dict(schema=rt.SCHEMA,status='running',method='Reviewed boundary then pinned Cell Lumen hierarchy perturbation',
        coordinate_system=dict(order='xyz',units='raw_voxel',spacing_xyz=spacing.tolist(),
                               spacing_units='relative XY pixels, not micrometers'),
        events_file='events.jsonl',lineage_file='lineage.json',frames=[],input_directory=str(args.input_dir),
        start=start,end=args.end,config_path=str(args.config),config_sha256=rt.sha(args.config),
        code_sha256=rt.sha(resources['runtime']),resources=stamp['resources'],
        gt_reads=1,manual_initialization=True,initialization=seed,solver_seconds=args.solver_seconds,
        driver_sha256=rt.sha(__file__),continuation_provenance='resume_provenance',
        future_gt_reads=0,nn_training=False,ml_enabled=False,settings=settings,trace_scope='full',
        detector_mode='native_brightness_only',created_unix=time.time(),
        limitations=['Only the first frame is supplied by the user; later frames are predictions.',
                     'This is the initial hierarchy pass; subsequent joint refinement is a separate recorded stage.',
                     'All evaluated perturbations are recorded. Short native detection retries are not learning.'])
    nc=out/'brightness_config.yaml'
    resolved=rt.brightness_config(yaml.safe_load(resources['source_config'].read_text()))
    nc.write_text(yaml.safe_dump(resolved,sort_keys=False))
    manifest['brightness_config_sha256']=rt.sha(nc)
    lineage=dict(schema=rt.SCHEMA,coordinate_system=manifest['coordinate_system'],gt_reads=1,
                 initialization=seed,frames=[],edges=[],decisions=[])
    previous=[];serial=1
    try:
        for i,(f,path) in enumerate(paths.items()):
            rt.check_cancelled()
            checkpoint=out/'checkpoints'/f'f{f:04}.json'
            shard=out/'trace'/f'f{f:04}.jsonl.gz'
            image_hash=retry_io(lambda:rt.sha(path))
            with tifffile.TiffFile(path) as check:
                shape=check.series[0].shape
                if len(shape)!=3 or shape[0]<2:
                    raise ValueError('Raw TIFF is not a readable complete 3D stack: '+str(path))
            if checkpoint.exists():
                cp=json.loads(checkpoint.read_text())
                if cp['image_sha256']!=image_hash or rt.sha(shard)!=cp['events_sha256']:
                    raise ValueError('Changed frame checkpoint')
                record=cp['frame_record'];previous=cp['cells'];serial=cp['next_id']
                edges=cp['edges'];decision=cp['decision']
                print(json.dumps(dict(stage='resumed',frame=f)),flush=True)
            else:
                fd=out/'segmentation'/f'f{f:04}';fd.mkdir(parents=True,exist_ok=True)
                csvpath=fd/'cells.csv';log=fd/'native.log';detpath=fd/'detections.json'
                native_receipt=fd/'parsed_receipt.json'
                command=[str(resources['binary']),'--cell-lumen',str(path),str(fd),str(nc),str(csvpath)]
                if native_receipt.exists():
                    dr=json.loads(native_receipt.read_text())
                    if (dr['image_sha256']!=image_hash or dr['config_sha256']!=rt.sha(nc)
                        or rt.sha(csvpath)!=dr['csv_sha256'] or rt.sha(log)!=dr['log_sha256']):
                        raise ValueError('Changed native detection checkpoint')
                    candidates,zscale=rt.read_native_csv(csvpath,log.read_text(),f)
                else:
                    if (fd/'primary_attempt').exists():
                        raise ValueError('Incomplete native attempt requires review, preserved in '+str(fd))
                    print(json.dumps(dict(stage='segmentation',frame=f,end=args.end)),flush=True)
                    with log.open('w') as h:
                        p=subprocess.Popen(command,stdout=h,stderr=subprocess.STDOUT)
                        rt._CHILD=p
                        while p.poll() is None:
                            rt.check_cancelled();time.sleep(.2)
                        rt._CHILD=None
                    if p.returncode:raise RuntimeError('Native detection failed; see '+str(log))
                    candidates,zscale=rt.read_native_csv(csvpath,log.read_text(),f)
                    write(native_receipt,dict(image_sha256=image_hash,config_sha256=rt.sha(nc),
                          csv_sha256=rt.sha(csvpath),log_sha256=rt.sha(log)))
                write(detpath,dict(frame=f,cells=candidates,native_z_scale=zscale))
                with tifffile.TiffFile(path) as tf:shape=list(tf.series[0].shape)
                record=dict(frame=f,image_path=str(path),image_sha256=image_hash,shape_zyx=shape,
                    detections_path=str(detpath.relative_to(out)),detection_sha256=rt.sha(detpath),
                    native_csv=str(csvpath.relative_to(out)),native_csv_sha256=rt.sha(csvpath),
                    native_log=str(log.relative_to(out)),native_log_sha256=rt.sha(log),
                    native_z_scale=zscale,command=command,detections_reused=False)
                # Original Trace emits the exact runtime schema; gzip only after readback.
                td=out/'trace_work'/f'f{f:04}';td.mkdir(parents=True,exist_ok=True)
                previous_attempt=td/'events.jsonl'
                if previous_attempt.exists():
                    preserved=out/'failed_trace_attempts'/f'f{f:04}_{int(time.time())}.jsonl.gz'
                    preserved.parent.mkdir(exist_ok=True)
                    raw=previous_attempt.read_bytes();preserved.write_bytes(gzip.compress(raw,compresslevel=1,mtime=0))
                    if gzip.decompress(preserved.read_bytes())!=raw:raise ValueError('Failed-attempt trace archive mismatch')
                    previous_attempt.unlink()
                trace=rt.Trace(td,'full')
                try:
                    if i==0:
                        previous=copy.deepcopy(seed['cells']);serial=len(previous)+1;edges=[];decision=None
                        for cell in previous:
                            trace.emit(frame=f,cell_id=cell['cell_id'],kind='initialization',
                                hypothesis_id='reviewed_boundary',previous=[],proposed=[cell],accepted=[cell],
                                cost_before=None,cost_after=None,terms={},decision='accepted',
                                reason='User supplied reviewed boundary. This frame was not inferred.')
                    else:
                        volume=retry_io(lambda:tifffile.imread(path))
                        previous,edges,serial,decision=rt.track_frame(volume,previous,candidates,f,
                            trace,settings,spacing,serial)
                        del volume
                finally:trace.close()
                raw=(td/'events.jsonl').read_bytes();shard.parent.mkdir(exist_ok=True)
                shard.write_bytes(gzip.compress(raw,compresslevel=1,mtime=0))
                if gzip.decompress(shard.read_bytes())!=raw:raise ValueError('Trace compression failed')
                (td/'events.jsonl').unlink();td.rmdir()
                cp=dict(frame=f,frame_record=record,image_sha256=image_hash,cells=previous,edges=edges,
                        decision=decision,next_id=serial,events_sha256=rt.sha(shard),
                        events_uncompressed_sha256=digest_bytes(raw),event_count=trace.seq)
                write(checkpoint,cp)
            manifest['frames'].append(record)
            lineage['frames'].append(dict(frame=f,cells=previous));lineage['edges'].extend(edges)
            if decision:lineage['decisions'].append(decision)
            write(out/'lineage.json',lineage);write(out/'manifest.json',manifest)
            print(json.dumps(dict(stage='tracking_committed',frame=f,end=args.end,cells=len(previous))),flush=True)
        # Offset-index Studio expects plain JSONL. Only one concatenated copy is needed.
        seq=0
        with (out/'events.jsonl').open('w') as dest:
            for f in paths:
                with gzip.open(out/'trace'/f'f{f:04}.jsonl.gz','rt') as src:
                    for line in src:
                        event=json.loads(line);event['seq']=seq;seq+=1
                        dest.write(json.dumps(event,ensure_ascii=False,allow_nan=False,separators=(',',':'))+'\n')
        manifest.update(status='complete',event_count=seq,events_sha256=rt.sha(out/'events.jsonl'),
                        lineage_sha256=rt.sha(out/'lineage.json'),completed_unix=time.time())
        write(out/'manifest.json',manifest)
        write(out/'prediction_seal.json',dict(status='complete',schema=rt.SCHEMA,gt_reads=1,
              future_gt_reads=0,manual_initialization=True,manifest_sha256=rt.sha(out/'manifest.json'),
              events_sha256=manifest['events_sha256'],lineage_sha256=manifest['lineage_sha256']))
    except BaseException as e:
        manifest.update(status='failed',error=str(e))
        write(out/'manifest.json',manifest);raise

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('config','seed','input-dir','output'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--end',type=int,required=True)
    p.add_argument('--solver-seconds',type=float,default=120.)
    p.add_argument('--resume-budget-only',action='store_true')
    args=p.parse_args()
    signal.signal(signal.SIGTERM,rt.cancel);signal.signal(signal.SIGINT,rt.cancel)
    run(args)
