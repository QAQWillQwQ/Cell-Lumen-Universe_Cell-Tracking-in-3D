import copy,unittest
import numpy as np
from hayes_tracking.scene_component import review_components
from test_scene_component import fixture,option,body,evidence,history

class ComponentScopeTests(unittest.TestCase):
 def execute(self,p,c,o,s,k):return review_components(np.zeros((30,30,90)),p,c,o,s,k,[1.,1.,1.],evidence,history)
 def shared_fixture(self,selected=False):
  p,c,o,s,k=fixture();p += [body('D',50),body('E',57)];c.append(body('d4',50))
  normal=option('D_normal',3,[4],50,.01);dead=dict(hypothesis_id='E_dead',parent_index=4,source_indices=[],cells=[],kind='disappearance',terms=dict(total=1.05))
  shared=[option('shared_D',3,[4],50,.01,.01),option('shared_E',4,[],57,.01,.01)]
  for x in shared:x['shared_observation']=dict(group_id='DE',parent_indices=[3,4],source_indices=[4])
  o += [normal,dead]+shared;s += shared if selected else [normal,dead]
  return p,c,o,s,k
 def test_unaccepted_shared_group_cannot_poison_ordinary_component(self):
  p,c,o,s,k=self.shared_fixture();new,a=self.execute(p,c,o,s,k)
  self.assertTrue(a['changed']);self.assertEqual({x['hypothesis_id'] for x in new},{'A_stay','B_stay','C_fragments','D_normal','E_dead'})
  self.assertEqual(a['conditional_search_scope']['excluded_count'],2)
 def test_existing_shared_pair_remains_whole_and_locked(self):
  p,c,o,s,k=self.shared_fixture(selected=True);new,a=self.execute(p,c,o,s,k)
  self.assertTrue(a['changed']);self.assertEqual(set(a['conditional_search_scope']['locked_current_event_ids']),{'shared_D','shared_E'})
  self.assertTrue({'shared_D','shared_E'} <= {x['hypothesis_id'] for x in new})
 def test_existing_division_is_fixed_while_other_component_repairs(self):
  p,c,o,s,k=fixture();p.append(body('D',55));c += [body('d4',50),body('d5',60)]
  div=option('D_division',3,[4,5],50,.01,1.,kind='division');div['cells'].append(body('D_right',60))
  cheap=option('D_collapse',3,[4,5],55,.001,.001,8.,'merge_correction');o += [div,cheap];s.append(div)
  new,a=self.execute(p,c,o,s,k);self.assertTrue(a['changed']);self.assertIn('D_division',{x['hypothesis_id'] for x in new})
  self.assertEqual(a['conditional_search_scope']['locked_current_event_ids'],['D_division'])
 def test_selected_disappearance_can_still_recover_observed_identity(self):
  p,c,o,s,k=fixture();dead=dict(hypothesis_id='B_dead',parent_index=1,source_indices=[],cells=[],kind='disappearance',terms=dict(total=1.05))
  s[1]=dead;s[2]=next(x for x in o if x['hypothesis_id']=='C_fragments');o=[x for x in o if x['hypothesis_id'] not in ('displaced_B','displaced_C')];o.append(dead)
  new,a=self.execute(p,c,o,s,k);self.assertTrue(a['changed']);self.assertIn('B_stay',{x['hypothesis_id'] for x in new})
  self.assertNotIn('B_dead',a['conditional_search_scope']['locked_current_event_ids'])

if __name__=='__main__':unittest.main()
