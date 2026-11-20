"""Capture exact Python ancestry decisions with isolated image callbacks.

Callback witnesses are accepted only by the test driver, never the production
TIFF interface. No dataset annotations or production frame results are read.
"""
import argparse
from copy import deepcopy
import hashlib
import importlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np
import yaml


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--scripts', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    sys.path[:0] = [str(args.scripts), str(args.scripts/'tests')]
    from hayes_tracking.scene_ancestry import ancestral_basin_separation as reference
    from hayes_joint import physical_evidence
    module = importlib.import_module('test_scene_ancestry')
    active = ['reference_test']
    records = []

    def capture(lineage, frame, parents, indices, spacing, image_loader):
        request = deepcopy(dict(operation='ancestry_test', lineage=lineage, frame=frame,
            parents=parents, indices=indices, spacing=np.asarray(spacing).tolist()))
        before = deepcopy(lineage)
        current_frame = [None]
        calls, witnesses = [], []
        old_saddle = physical_evidence._saddle

        def loader(f):
            current_frame[0] = f
            return image_loader(f)

        def saddle(image, bodies, physical_spacing):
            value = float(old_saddle(image, bodies, physical_spacing))
            observed = deepcopy(dict(frame=current_frame[0], cells=bodies,
                                     spacing=physical_spacing.tolist()))
            calls.append(observed)
            witnesses.append(dict(observed, value=value))
            return value

        with patch.object(physical_evidence, '_saddle', side_effect=saddle):
            audit = reference(lineage, frame, parents, indices, spacing, loader)
        assert lineage == before
        request['test_callback_witnesses'] = witnesses
        folder = args.output/f'{len(records):03d}_{active[0]}'
        folder.mkdir()
        try:
            text = json.dumps(request, ensure_ascii=True, allow_nan=False, indent=2)+'\n'
            source = folder/'request.json'
        except ValueError:
            text = yaml.safe_dump(request, sort_keys=False)
            source = folder/'request.yaml'
        source.write_text(text)
        expected = folder/'expected.json'
        expected.write_text(json.dumps(dict(status='evaluated', audit=audit, calls=calls),
                                      ensure_ascii=True, allow_nan=False, indent=2)+'\n')
        records.append(dict(name=folder.name, operation=request['operation'], request=str(source),
            expected=str(expected), request_sha256=sha(source), expected_sha256=sha(expected)))
        return audit

    module.ancestral_basin_separation = capture
    names = unittest.defaultTestLoader.getTestCaseNames(module.AncestorTests)
    for name in names:
        active[0] = name.removeprefix('test_')
        result = unittest.TestResult()
        module.AncestorTests(name).run(result)
        assert result.wasSuccessful(), (name, result.errors, result.failures)

    def base():
        test = module.AncestorTests();test.setUp()
        return deepcopy(test.lineage), deepcopy([test.a, test.b])

    malformed = ['duplicate_frame', 'duplicate_identity', 'missing_previous_frame',
        'missing_parent_identity', 'missing_incoming', 'missing_ancestor', 'nonadjacent',
        'invalid_kind', 'three_children', 'missing_sibling_parent_id', 'numeric_sibling_parent_id',
        'wrong_sibling_kind', 'shape_mismatch', 'empty_indices', 'one_index', 'duplicate_index',
        'negative_indices', 'reversed_indices', 'unicode_identity']
    for name in malformed:
        active[0] = name
        lineage, parents = base();indices = [0, 1]
        if name == 'duplicate_frame':lineage['frames'].append(deepcopy(lineage['frames'][0]))
        elif name == 'duplicate_identity':lineage['frames'][0]['cells'].append(deepcopy(lineage['frames'][0]['cells'][0]))
        elif name == 'missing_previous_frame':lineage['frames'].pop()
        elif name == 'missing_parent_identity':parents[1]['cell_id'] = 'not_observed'
        elif name == 'missing_incoming':lineage['edges'].pop(0)
        elif name == 'missing_ancestor':lineage['frames'][0]['cells'].pop()
        elif name == 'nonadjacent':lineage['edges'][1]['from_frame'] = 0
        elif name == 'invalid_kind':lineage['edges'][0]['kind'] = 'fusion'
        elif name == 'three_children':
            lineage['frames'][1]['cells'].append(module.body('D', 17., 'P'))
            lineage['edges'].append(module.edge('P', 'D', 'division'))
        elif name == 'missing_sibling_parent_id':del lineage['frames'][1]['cells'][2]['parent_id']
        elif name == 'numeric_sibling_parent_id':lineage['frames'][1]['cells'][2]['parent_id'] = 5
        elif name == 'wrong_sibling_kind':lineage['edges'][2]['kind'] = 'continuation'
        elif name == 'shape_mismatch':parents[1]['shape_matrix'][0][0] = 1.1
        elif name == 'empty_indices':indices = []
        elif name == 'one_index':indices = [0]
        elif name == 'duplicate_index':indices = [0, 0]
        elif name == 'negative_indices':indices = [-2, -1]
        elif name == 'reversed_indices':indices = [1, 0]
        elif name == 'unicode_identity':
            mapping = {'A': '🦠一', 'P': '1e-300', 'B': 'b\n"\\', 'C': 'é'}
            for row in lineage['frames']:
                for cell in row['cells']:
                    cell['cell_id'] = mapping.get(cell['cell_id'], cell['cell_id'])
                    if cell['parent_id'] is not None:cell['parent_id'] = mapping.get(cell['parent_id'], cell['parent_id'])
            for edge in lineage['edges']:
                for key in ['from_cell_id', 'to_cell_id']:edge[key] = mapping[edge[key]]
            parents = deepcopy(lineage['frames'][1]['cells'][:2])
        with patch.object(physical_evidence, '_saddle', return_value=.2):
            capture(lineage, 3, parents, indices, [1., 1., 2.], lambda f: None)

    for label, value in [('zero', 0.), ('negative_zero', -0.), ('positive_min', np.nextafter(0., 1.)),
                         ('negative_min', np.nextafter(0., -1.)), ('nan', float('nan')),
                         ('positive_inf', float('inf')), ('negative_inf', -float('inf'))]:
        active[0] = 'strict_saddle_'+label
        lineage, parents = base()
        with patch.object(physical_evidence, '_saddle', return_value=value):
            capture(lineage, 3, parents, [0, 1], [1., 1., 1.], lambda f: None)

    for values in [(0., .2), (0., 0.)]:
        active[0] = 'multiple_ancestors_'+('positive' if values[-1] > 0 else 'no_positive')
        lineage, parents = base()
        previous = deepcopy(lineage['frames'][0]);previous['frame'] = 0
        for cell in previous['cells']:cell['center_xyz'][1] -= .25
        lineage['frames'].insert(0, previous)
        for cell in previous['cells']:
            lineage['edges'].append(dict(from_frame=0, from_cell_id=cell['cell_id'], to_frame=1,
                                        to_cell_id=cell['cell_id'], kind='continuation'))
        with patch.object(physical_evidence, '_saddle', side_effect=values):
            capture(lineage, 3, parents, [0, 1], [1., 2., 3.], lambda f: None)

    sources = [args.scripts/'hayes_tracking/scene_ancestry.py', args.scripts/'tests/test_scene_ancestry.py']
    receipt = dict(status='reference_ready_native_not_run', requests=len(records), fixtures=records,
        existing_unittests_replayed=len(names), sources=[dict(path=str(p), sha256=sha(p)) for p in sources],
        scope='Isolated ancestry policy and traversal. Test witnesses bind exact frames, actual bodies, spacing and callback ordering. Production ancestry accepts raw TIFF only. No dataset GT or inferred answers loaded.')
    (args.output/'receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps(dict(requests=len(records), existing_tests=len(names))))


if __name__ == '__main__':main()
