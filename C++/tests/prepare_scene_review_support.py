"""Small deterministic controls for common scene orchestration policy."""
import argparse,copy,hashlib,json,sys
from pathlib import Path

def main():
    p=argparse.ArgumentParser();p.add_argument('--scripts',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--rejection-receipt',type=Path)
    a=p.parse_args();sys.path.insert(0,str(a.scripts))
    from hayes_tracking import scene_assignment as s,scene_completion as completion
    from hayes_tracking.assignment import selected_conflicts
    from hayes_tracking.scene_evidence import MODELS
    a.output.mkdir(parents=True,exist_ok=False);records=[]
    def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    def ref(q):
        op=q['operation']
        if op=='options':return dict(options=s.options_with_endpoints(q['parents'],q['candidates'],q['hypotheses'],q['birth_cost'],q['death_cost']))
        if op=='feasible':return dict(feasible=s.feasible_scene(q['scene'],q['parents'],q['sources'],q['outside']))
        if op=='key':return dict(key=s.scene_key(q['scene']))
        if op=='enumerate':
            scenes,outside=s.enumerate_scenes(q['chosen'],q['options'],q['merge'],q['death'],check_outside_geometry=q.get('check_outside',True));return dict(scenes=scenes,outside=outside)
        if op=='priors':
            priors,audit=s.structural_identity_priors(q['scenes'],q['settings']);return dict(priors=priors,audit=audit)
        if op=='competition':
            components=s.identity_competition_components(q['original'],q['options'],q['regions'],q['parents']);return dict(components=[dict(edge=edge,audit=audit) for edge,audit in sorted(components.items())])
        if op=='solver_record':
            report=copy.deepcopy(q['report'])
            try:s._record_solver_selection(report,q['original'],q['chosen']);return dict(accepted=True,report=report)
            except ValueError as e:return dict(accepted=False,reason=str(e))
        if op=='identity_basis':
            evidence=copy.deepcopy(q['evidence']);s._record_identity_basis(evidence,q['audit']);return dict(evidence=evidence)
        if op=='spaced_json':
            text=json.dumps(q['value'],sort_keys=True,allow_nan=False);return dict(json=text,sha256=hashlib.sha256(text.encode()).hexdigest())
        if op=='completion':
            try:completion.require_completed_scene_evidence(q['value']);return dict(accepted=True)
            except RuntimeError as e:
                reason=str(e)
                if reason.startswith('Unverified dominance rejection'):reason=reason.split(': ',1)[0]
                return dict(accepted=False,reason=reason)
        if op=='compact':return dict(value=completion.compact_scene_review(q['value']))
        if op=='conflicts':
            internal,external,details=selected_conflicts(q['options'],q['selected']);return dict(internal=sorted(internal),external=sorted(external),details=details)
        raise ValueError(op)
    def add(name,operation,**q):
        q=dict(operation=operation,**copy.deepcopy(q));before=copy.deepcopy(q);expected=dict(status='evaluated',result=ref(q));assert q==before
        request=a.output/(name+'.request.json');result=a.output/(name+'.expected.json');request.write_text(json.dumps(q,allow_nan=False)+'\n');result.write_text(json.dumps(expected,allow_nan=False)+'\n');records.append(dict(name=name,request=str(request),expected=str(result),request_sha256=sha(request),expected_sha256=sha(result)))
    def body(name,x,r=2.):return dict(cell_id=name,center_xyz=[float(x),10.,10.],shape_matrix=[[r*r,0.,0.],[0.,r*r,0.],[0.,0.,r*r]])
    def option(name,pi,sources,cells,total=1.,kind='continuation'):return dict(hypothesis_id=name,parent_index=pi,source_indices=sources,cells=cells,terms=dict(total=total,motion=0.,shape=0.,complexity=0.),kind=kind)
    parents=[body('a',8),body('b',16),body('c',40)];candidates=[body('d0',8),body('d1',16),body('d2',40)]
    m=option('merge',0,[0,1],[body('big',12,6)],.8,'merge_correction');d=option('b_disappearance',1,[],[],1.05,'disappearance');left=option('a_cont',0,[0],[candidates[0]],1.1);right=option('b_cont',1,[1],[candidates[1]],1.1);third=option('third',2,[2],[candidates[2]])
    basic=dict(chosen=[m,d],options=[m,left,right,d],merge=m,death=d)
    add('endpoints_empty','options',parents=[],candidates=[],hypotheses=[],birth_cost=1.2,death_cost=1.05)
    add('endpoints_order','options',parents=parents,candidates=candidates,hypotheses=[left,m,right],birth_cost=1.2,death_cost=1.05)
    add('enumerate_two','enumerate',**basic)
    add('enumerate_outside_block','enumerate',**dict(basic,chosen=[m,d,dict(third,cells=[body('block',16)])]))
    add('enumerate_graph_ignores_outside','enumerate',**dict(basic,chosen=[m,d,dict(third,cells=[body('block',16)])],check_outside=False))
    duplicate=dict(left,hypothesis_id='aa_equal');higher=dict(left,hypothesis_id='00_expensive',terms=dict(left['terms'],total=3.))
    add('enumerate_compression_tie','enumerate',**dict(basic,options=[m,higher,duplicate,left,right,d]))
    add('selected_geometry_retained','enumerate',**dict(basic,options=[dict(m,hypothesis_id='cheap_merge',terms=dict(m['terms'],total=.1)),m,left,right,d]))
    shared=dict(group_id='pair',parent_indices=[0,1],source_indices=[0]);coarse=dict(m,hypothesis_id='one_source',source_indices=[0]);sa=dict(left,source_indices=[0],shared_observation=shared);sb=dict(right,source_indices=[],shared_observation=shared);motion=dict(sb,hypothesis_id='b_motion',cells=[body('b',17)],terms=dict(right['terms'],total=5.));same=dict(motion,hypothesis_id='duplicate',terms=dict(right['terms'],total=6.))
    add('shared_motion_kept','enumerate',chosen=[coarse,d],options=[coarse,d,sa,sb,motion,same],merge=coarse,death=d)
    add('shared_incomplete_rejected','enumerate',chosen=[coarse,d],options=[coarse,d,sa,dict(sb,shared_observation=None)],merge=coarse,death=d)
    for name,scene in [('ordinary_key',[right,left]),('shared_key',[sb,sa]),('empty_key',[])]:add(name,'key',scene=scene)
    for name,scene,ps,ss,outside in [('valid',[left,right],[0,1],[0,1],[]),('duplicate_parent',[left,left],[0,1],[0,1],[]),('duplicate_source',[left,dict(right,source_indices=[0])],[0,1],[0,1],[]),('outside_collision',[left,right],[0,1],[0,1],[dict(third,cells=[body('block',16)])]),('birth',[dict(left,parent_index=None,kind='birth')],[None],[0],[]),('empty',[],[],[],[])]:add('feasible_'+name,'feasible',scene=scene,parents=ps,sources=ss,outside=outside)
    opts=[option('internal',0,[0],[body('a',0),body('b',1)]),option('touch',1,[1],[body('c',2)]),option('far',2,[2],[body('d',10)])]
    for name,sel in [('all',[0,1,2]),('reverse',[2,1,0]),('subset',[1,2]),('duplicate',[1,1]),('empty',[])]:add('conflicts_'+name,'conflicts',options=opts,selected=sel)
    for name,x in [('below',1.9999999999999998),('at',2.),('above',2.0000000000000004)]:add('containment_'+name,'conflicts',options=[option('a',0,[0],[body('a',0)]),option('b',1,[1],[body('b',x)])],selected=[0,1])
    settings=dict(birth_cost=1.2,disappearance_cost=1.05)
    add('priors_regular','priors',scenes={'selected':[m,d],'alternative':[left,right]},settings=settings)
    add('priors_empty','priors',scenes={},settings={})
    for name,value in [('missing',None),('nan_string','nan'),('inf_string','inf'),('nonnumeric','bad'),('empty_list',[]),('bool',True),('numeric_string','0.25'),('subnormal',5e-324)]:
        bad=copy.deepcopy(left)
        if value is None:del bad['terms']['motion']
        else:bad['terms']['motion']=value
        add('prior_'+name,'priors',scenes={'selected':[bad],'later':[right]},settings=settings)
    for name,kind,terms in [('unobserved_missing','unobserved_continuation',left['terms']),('explicit_penalty','continuation',dict(left['terms'],unobserved_penalty=.1)),('sum_overflow','continuation',dict(left['terms'],motion=1e308,shape=1e308))]:add('prior_'+name,'priors',scenes={'selected':[dict(left,kind=kind,terms=terms)]},settings=settings)
    add('prior_plan_sum_overflow','priors',scenes={'selected':[dict(left,terms=dict(left['terms'],motion=1e308)),dict(right,terms=dict(right['terms'],motion=1e308))]},settings=settings)
    add('prior_endpoint_missing','priors',scenes={'selected':[d]},settings={})
    add('competition_one','competition',original=[m,d],options=[m,d,left,right],regions=[['merge','b_disappearance']],parents=parents)
    m2=option('merge2',2,[2,3],[body('big2',44,6)],.8,'merge_correction');c=option('c_cont',2,[2],[body('c',40)]);b2=option('b_other',1,[3],[body('b2',48)])
    add('competition_shared_death','competition',original=[m,d,m2],options=[m,d,m2,left,right,c,b2],regions=[['merge2','b_disappearance'],['merge','b_disappearance']],parents=parents)
    add('competition_no_independent','competition',original=[m,d],options=[m,d],regions=[['merge','b_disappearance']],parents=parents)
    report=dict(objective=1.85,status='optimal',mip_gap=0.,alternatives=[dict(hypothesis_id=o['hypothesis_id'],selected=o in [m,d]) for o in [m,d,left,right]])
    add('record_solver_alternatives','solver_record',report=report,original=[m,d],chosen=[left,right])
    add('record_solver_absent','solver_record',report={},original=[m,d],chosen=[left,right])
    old=copy.deepcopy(report);s._record_solver_selection(old,[m,d],[left,right]);add('record_solver_repeat','solver_record',report=old,original=[left,right],chosen=[m,d])
    add('record_solver_unknown','solver_record',report=report,original=[m,d],chosen=[dict(left,hypothesis_id='new')])
    for name,value in [('absent',{}),('empty',dict(identity_resolution='')),('existing',dict(identity_resolution='old'))]:add('basis_'+name,'identity_basis',evidence=value,audit=dict(policy='explicit test basis'))
    add('default_json_hash','spaced_json',value=[['002','🦠 quote\" , : \\'],[0.0,-0.0,5e-324,1e20],{'z':2,'a':1}])
    for status in ['flat_image','insufficient_blocks','outside_image','needs_review']:add('completion_'+status,'completion',value=dict(status=status))
    for status in ['resource_limit','fit_failed','invalid_input']:add('completion_nested_'+status,'completion',value=dict(status='unchanged',division_review={'reviews':[{'image_evidence':dict(status=status,reason='test failure')}]}))
    models=[dict(background=b,template=t,status='scored') for b,t in MODELS]
    for name,value in [('full',models),('missing',models[:-1]),('duplicate',models[:-1]+[models[0]]),('failed',models[:-1]+[dict(models[-1],status='resource_limit')])]:add('completion_models_'+name,'completion',value=dict(status='needs_review',model_reports=value))
    add('compact_nested','compact',value={'division_review':{'reviews':[{'changed':True,'alternatives':[{'hypothesis_id':'candidate','eligible':True,'positive_support':{'supported':True,'models':['large arrays']},'image_evidence':{'status':'selected','model_reports':['large arrays']}}]}]},'positive_support':{},'literal':['001',None,False]})
    if a.rejection_receipt:
        proof=json.loads(a.rejection_receipt.read_text());proof=proof.get('result',proof)
        completion.require_completed_scene_evidence(proof);add('completion_verified_rejection','completion',value={'review':proof})
        for name,modify in [('changed',lambda r:r.update(changed=True)),('missingproof',lambda r:r.pop('rejection_proof'))]:
            bad=copy.deepcopy(proof);modify(bad);add('completion_bad_rejection_'+name,'completion',value={'review':bad})
    (a.output/'receipt.json').write_text(json.dumps(dict(fixtures=records,total=len(records),reference_sources={str(a.scripts/f):sha(a.scripts/f) for f in ['hayes_tracking/scene_assignment.py','hayes_tracking/scene_completion.py','hayes_tracking/assignment.py','hayes_tracking/scene_evidence.py']}),indent=2)+'\n');print(json.dumps(dict(total=len(records),output=str(a.output))))
if __name__=='__main__':main()
