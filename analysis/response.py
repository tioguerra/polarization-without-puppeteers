"""Response probability at reach 20: outcomes, replies and overwritten rejections. Runs no simulations."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
from statistics import median
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy.stats import binomtest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import load, SEEDS, SNAPSHOTS, ISSUE, values, blocs, two_sides, wilson

FINE = [.30, .35, .40, .45]
OLD = [0, .05, .10, .25, .50, .75, 1]

def overwritten(rejected, consumed, population=400):
    """Bounds for a run starting with empty pending slots."""
    balance = rejected - consumed
    assert balance >= 0
    return max(0, balance - population), balance


def measure(path):
    d = load(path)
    c = d['configuration']
    p = c.get('replyProbability', int(d['reply'] == 'yes'))
    assert c == dict(schema=1, listeners='20', reach=20, reply='yes' if p else 'no',
                     movement='yes', catalog='usual', beta=None, seed=d['seed'], rounds=3000,
                     replyMode='weighted', diagnostics=True, snapshots=[0, *SNAPSHOTS],
                     detail=[50,100], person=-1, first=0, **({'replyProbability':p} if p in FINE+OLD[1:-1] else {}))
    assert all(c[k] == d[k] for k in ('seed','rounds','listeners','reach','reply','movement','catalog','beta'))
    assert sorted(map(int,d['snapshots'])) == [0,*SNAPSHOTS]
    assert len(d['details']) == 800 and len(d['diagnostics']) == 30
    assert [e['utterance'] for e in d['details']] == [400*r+i for r in (50,100) for i in range(400)]
    w = d['diagnostics']
    for i,a in enumerate(w):
        assert (a['start'],a['end'],a['turns']) == (100*i,100*i+100,40000)
        assert a['pending'] == a['eligible']+a['noAlternative']
        assert a['eligible'] == a['replies']+a['declined']
        assert [a['hearings'],a['rejections']] == d['heard'][2*i:2*i+2]
    def total(key,start=0):
        return sum(a[key] for a in w[start:])
    stats = d['stats']
    for a,b in [('turns','messages'),('replies','replies'),('hearings','hearings'),('rejections','rejected')]:
        assert total(a) == stats[b]
    assert total('replies',10) == d['cascade']['replies']
    assert stats['accepted']+stats['rejected'] == stats['hearings']
    low,high = overwritten(stats['rejected'],total('pending'))
    m = np.array([a['m'] for a in d['snapshots']['3000']])
    assert m.shape == (400,120)
    counts = np.bincount(ISSUE[m.ravel()],minlength=40)
    v = values(m)
    label,n = blocs(v)
    metrics = dict(eligible=total('eligible')/total('turns'),gate=total('replies')/total('eligible'),
                   reply=total('replies')/total('turns'),late_reply=total('replies',10)/total('turns',10),
                   late_reject=total('rejections',10)/total('hearings',10),
                   lower=low/stats['rejected'],upper=high/stats['rejected'],
                   top5=int(sum(sorted(counts)[-5:]))/m.size,topics=int(np.count_nonzero(counts)))
    for r in (50,100):
        obs = [row for e in d['details'] if e['utterance']//400 == r for row in e['listeners']]
        middle = [o for _,cos,o in obs if abs(cos)<.25]
        metrics[f'mid{r}'] = len(middle)/len(obs)
        metrics[f'accept{r}'] = sum(o>0 for o in middle)/len(middle) if middle else None
        metrics[f'new{r}'] = sum(o==1 for o in middle)/len(obs)
    return dict(seed=d['seed'],p=p,initial=hashlib.sha256(json.dumps(d['snapshots']['0']).encode()).hexdigest(),
                raw_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),blocs=n,divided=n>=2,
                strict=n==2 and two_sides(v),full=n==1 and bool(np.all(label==0)),metrics=metrics)


def paired(a,b,key):
    plus,minus = [sum(x[key] and not y[key] for x,y in zip(left,right)) for left,right in ((a,b),(b,a))]
    l,r = [binomtest(k,len(a)).proportion_ci(.975,method='exact') for k in (plus,minus)]
    return [plus,minus,l.low-r.high,l.high-r.low]


def summarize(rows,levels):
    index = {(x['seed'],x['p']):x for x in rows}
    assert len(index)==len(rows) and set(index)=={(s,p) for s in SEEDS for p in levels}
    for s in SEEDS:
        assert len({index[s,p]['initial'] for p in levels})==1
    cells = {}
    previous = None
    for p in sorted(levels):
        group = [index[s,p] for s in SEEDS]
        cell = cells[str(p)] = {k:sum(row[k] for row in group) for k in ('full','divided','strict')}
        cell['strict_ci'] = wilson(cell['strict'],len(group))
        if previous:
            cell['vs_previous'] = {k:paired(group,previous,k) for k in ('divided','strict')}
        previous = group
        for k in group[0]['metrics']:
            vals = [x['metrics'][k] for x in group if x['metrics'][k] is not None]
            cell[k] = median(vals) if vals else None
            if len(vals)!=len(group): cell[k+'_n']=len(vals)
    return cells


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('out',type=Path)
    parser.add_argument('--historic',nargs=2,type=Path,metavar=('REFERENCE','N3'))
    parser.add_argument('--fine',type=Path)
    parser.add_argument('--cached',type=Path)
    args = parser.parse_args()
    assert not (args.cached and args.historic)
    rows = json.loads(args.cached.read_text())['runs'] if args.cached else []
    levels = (OLD if args.historic or args.cached else []) + (FINE if args.fine else [])
    paths = [f for folder in (args.historic or [])+([args.fine] if args.fine else []) for f in sorted(folder.glob('*.json.gz'))]
    assert levels and len(paths)+len(rows)==len(levels)*len(SEEDS)
    with ProcessPoolExecutor(2) as pool:
        rows.extend(pool.map(measure,paths,chunksize=4))
    summary = summarize(rows,levels)
    args.out.write_text(json.dumps(dict(cells=summary,runs=rows),allow_nan=False,indent=1))
    for p,c in summary.items(): print(p,c['full'],c['divided'],c['strict'],c['lower'],c['upper'])
