"""Reconstruct full versus partial bloc coverage for the main final-state figure."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

from common import REACHES, SEEDS, blocs, load, values


def classify(path):
    data = load(path)
    assert data['catalog']=='usual' and data['rounds']==3000 and data['movement']=='yes' and data['listeners']=='20'
    snapshot = data['snapshots']['3000']
    assert len(snapshot) == 400
    label, n = blocs(values([p['m'] for p in snapshot]))
    return dict(reach=data['reach'], reply=data['reply'], seed=data['seed'], blocs=n, unassigned=int((label<0).sum()))


def from_raw(raw, reference, jobs):
    expected = {(x['reach'],x['reply'],x['seed']):x['states']['3000']['blocs'] for x in reference}
    assert len(expected)==len(reference) and set(expected)=={(r,a,s) for r in REACHES for a in ('no','yes') for s in SEEDS}
    paths = sorted(raw.glob('*.json.gz'))
    assert len(paths)==len(expected)
    with ProcessPoolExecutor(jobs) as pool:
        rows = list(pool.map(classify,paths,chunksize=4))
    for row in rows:
        key = row['reach'],row['reply'],row['seed']
        assert expected.pop(key)==row['blocs'], key
    assert not expected
    return sorted(rows,key=lambda x:(x['reach'],x['reply'],x['seed']))


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--raw-main', type=Path, required=True)
    p.add_argument('--reference', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--jobs', type=int, default=8)
    a=p.parse_args()
    rows=from_raw(a.raw_main,json.loads(a.reference.read_bytes()),a.jobs)
    a.out.write_text(json.dumps(rows,separators=(',', ':'))+'\n')
    print(len(rows),'final states with verified coverage')
