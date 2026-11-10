import json
import unittest
from copy import deepcopy
from hayes_joint.classification_review import retain_uncertain_objects


class ClassificationReviewTests(unittest.TestCase):
    def source(self):
        return dict(frames=[dict(frame=f, cells=[dict(cell_id='A',center_xyz=[1,2,3],
                    shape_matrix=[[1,0,0],[0,1,0],[0,0,1]], cellLabels=[])]) for f in (1,2)],
                    edges=[dict(from_frame=1, to_frame=2, from_cell_id='A',to_cell_id='A',kind='continuation')])

    def proposed(self):
        original=self.source();prediction=deepcopy(original)
        for frame in prediction['frames']:
            c=frame['cells'][0];c['cellLabels']=['Abnormal Spheroid','other']
            c['abnormal_review']=dict(status='needs_review',relative_evidence=1e9,model='persistent fixed patch')
        return original,prediction

    def test_even_large_unconfirmed_score_does_not_exclude_track(self):
        original,pred=self.proposed();before=deepcopy(pred)
        result,report=retain_uncertain_objects(pred,original)
        self.assertEqual(pred,before);self.assertEqual(result['edges'],pred['edges'])
        self.assertEqual(report['observations_retained'],2)
        for new,old in zip(result['frames'],pred['frames']):
            a,b=new['cells'][0],old['cells'][0]
            self.assertEqual(a['cellLabels'],['other'])
            for key in ('center_xyz','shape_matrix','cell_id','abnormal_review'):self.assertEqual(a[key],b[key])
            self.assertEqual(a['classification_review']['status'],'uncertain_retained')

    def test_protect_original_per_frame_without_spreading_label(self):
        original,pred=self.proposed()
        original['frames'][0]['cells'][0]['cellLabels']=json.dumps(['Abnormal Spheroid'])
        result,report=retain_uncertain_objects(pred,original)
        self.assertIn('Abnormal Spheroid',result['frames'][0]['cells'][0]['cellLabels'])
        self.assertNotIn('Abnormal Spheroid',result['frames'][1]['cells'][0]['cellLabels'])
        self.assertEqual(report['observations_retained'],1)

    def test_preserve_explicit_confirmation_and_unknown_provenance(self):
        original,pred=self.proposed()
        pred['frames'][0]['cells'][0]['category_confirmation']=dict(status='confirmed',source='human')
        del pred['frames'][1]['cells'][0]['abnormal_review']
        result,report=retain_uncertain_objects(pred,original)
        self.assertEqual(result,pred);self.assertFalse(report['changes'])

    def test_idempotent_and_preserve_all_inputs(self):
        original,pred=self.proposed()
        result,_=retain_uncertain_objects(pred,original)
        again,report=retain_uncertain_objects(result,original)
        self.assertEqual(again,result);self.assertEqual(report['observations_retained'],0)


if __name__=='__main__':unittest.main()
