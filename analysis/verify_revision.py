"""Rebuild the revision summary from the deposited audit inputs and check its hashes."""
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / 'results'
INPUTS = RESULTS / 'revision_inputs'
NAMES = {
    'catalog': 'catalogo.json', 'stored': 'medidas.json', 'audit': 'quadro.json',
    'n1': 'N1/n1.json', 'n3': 'N3/n3.json', 'n4': 'N4/n4.json',
}


def collect():
    parts = {name: (INPUTS / relative).read_bytes() for name, relative in NAMES.items()}
    a = {name: json.loads(data) for name, data in parts.items()}
    for name, new, total in [('n1', 100, 300), ('n3', 500, 500), ('n4', 200, 200)]:
        if (a[name]['n_new'], len(a[name]['by_seed'])) != (new, total):
            raise ValueError(f'Unexpected run count in {name}')
    return {
        'source_sha256': {NAMES[name]: sha256(data).hexdigest() for name, data in parts.items()},
        'catalog': a['catalog'],
        'stored': {k: v for k, v in a['stored'].items()
                   if k not in ('per_seed', 'thematic_by_seed', 'long_per_seed')},
        'audit': {k: v for k, v in a['audit'].items() if k != 'volume'},
        **{name: {k: v for k, v in a[name].items() if k != 'by_seed'} for name in ('n1', 'n3', 'n4')},
    }


if __name__ == '__main__':
    target = RESULTS / 'revision_numbers.json'
    data = json.dumps(collect(), ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + '\n'
    if target.read_bytes() != data.encode('utf-8'):
        raise SystemExit(f'Revision summary or input hashes do not match {target.relative_to(ROOT)}')
    print('Verified revision summary and all six input hashes (N1: 300, N3: 500, N4: 200 records).')
