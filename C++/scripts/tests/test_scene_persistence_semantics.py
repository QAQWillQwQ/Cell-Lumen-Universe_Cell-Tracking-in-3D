import copy,unittest
from hayes_tracking.scene_persistence import persistent_scene_choice
from test_scene_persistence import PersistenceTests

class PersistenceSemanticsTests(unittest.TestCase):
 def fixture(self):
  s,e,p,h=PersistenceTests().fixture();s.pop('b');return s,e,p,h
 def test_one_parent_one_body_multiple_fragments_is_continuation(self):
  s,e,p,h=self.fixture();s['a'][0].update(kind='merge_correction',source_indices=[0,2])
  name,a=persistent_scene_choice(s,e,p,h);self.assertEqual(name,'a');self.assertTrue(a['changed'])
 def test_division_or_invalid_ownership_is_not_independent_continuation(self):
  for case in ('division','two_bodies','same_parent','duplicate_sources','empty_unregistered'):
   s,e,p,h=self.fixture();x=s['a'][0]
   if case=='division':x.update(kind='division',cells=[{},{}])
   elif case=='two_bodies':x.update(kind='merge_correction',cells=[{},{}])
   elif case=='same_parent':s['a'][1]['parent_index']=0
   elif case=='duplicate_sources':s['a'][1]['source_indices']=[0]
   else:x['source_indices']=[]
   with self.subTest(case=case):self.assertIsNone(persistent_scene_choice(s,e,p,h)[0])

if __name__=='__main__':unittest.main()
