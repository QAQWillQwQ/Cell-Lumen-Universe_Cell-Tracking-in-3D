"""Python int() compatibility for the original screening setting."""
import argparse
import copy
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np
from prepare_residual_fixtures import digest, dump


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--python-source', type=Path, required=True)
    p.add_argument('--base-request', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args(); a.output.mkdir(parents=True, exist_ok=True)
    spec = importlib.util.spec_from_file_location('typed_reference', a.python_source)
    rt = importlib.util.module_from_spec(spec); sys.modules[spec.name] = rt
    spec.loader.exec_module(rt)
    source = json.loads(a.base_request.read_text())
    volume = np.fromfile(source['image']['raw_f64'], dtype='<f8').reshape(source['image']['shape_zyx'])
    fixtures = []
    for label, value in [('fractional_number', 3.5), ('boolean_true', True), ('integer_string', '3')]:
        folder = a.output / ('screen_type_' + label); folder.mkdir(exist_ok=True)
        request = copy.deepcopy(source)
        request['settings']['screen_voxels'] = value
        request['evaluations'] = request['evaluations'][2:4]
        domain = rt.Domain(volume, request['parent'], request['candidates'], request['settings'],
                           np.asarray(request['spacing_xyz']))
        expected = dict(status='scored', roi=domain.description, evaluations=[dict(
            name=e['name'], terms=domain.score(e['cells'], exact=e['exact']), valid=domain.valid(e['cells']))
            for e in request['evaluations']])
        dump(folder / 'request.json', request); dump(folder / 'expected.json', expected)
        fixtures.append(dict(name=folder.name, request=str(folder / 'request.json'),
                             expected=str(folder / 'expected.json'),
                             request_sha256=digest(folder / 'request.json'),
                             expected_sha256=digest(folder / 'expected.json')))
    dump(a.output / 'receipt.json', dict(status='reference_fixtures_ready_native_not_run',
         reference_source=str(a.python_source), reference_source_sha256=digest(a.python_source),
         fixtures=fixtures, total_evaluations=6,
         scope='Legal original Python int conversion for 3.5, True and quoted integer string. Invalid numeric strings are tested in native CLI contract separately.'))


if __name__ == '__main__':
    main()
