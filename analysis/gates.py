"""Which of the strict criteria fail in two-bloc communities?"""
from response import Path, json, load, np, values, blocs, two_sides, FINE, SEEDS
from collections import Counter
from concurrent.futures import ProcessPoolExecutor


def components(path):
    d = load(path)
    v = values([x['m'] for x in d['snapshots']['3000']])
    g = v @ v.T
    side = np.linalg.eigh(g)[1][:,-1] >= 0
    same = side[:,None] == side[None,:]
    upper = np.triu(np.ones_like(same), 1)
    size = min(side.mean(), (~side).mean())
    within = (g[upper & same] > 0).mean()
    across = (g[upper & ~same] < 0).mean() if size else 0.
    missed = ''.join(k for k,x,cut in [('s',size,.20),('w',within,.95),('a',across,.95)] if x<cut)
    assert (not missed)==two_sides(v)
    return dict(seed=d['seed'],p=d['configuration']['replyProbability'],blocs=blocs(v)[1],size=size,within=within,across=across,missed=missed)


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('raw',type=Path,help='directory with the *.json.gz of the fine group')
    parser.add_argument('response',type=Path,help='output of response.py that includes the fine group')
    parser.add_argument('out',type=Path)
    args=parser.parse_args()
    with ProcessPoolExecutor(2) as pool:
        rows=list(pool.map(components,sorted(args.raw.glob('*.json.gz')),chunksize=5))
    ref={(r['seed'],r['p']):r for r in json.loads(args.response.read_text())['runs'] if r['p'] in FINE}
    assert len(rows)==len(ref)==len({(x['seed'],x['p']) for x in rows})==len(FINE)*len(SEEDS)
    for x in rows:
        y=ref[x['seed'],x['p']]
        assert x['blocs']==y['blocs'] and y['strict']==(x['blocs']==2 and not x['missed'])
    for p in FINE:
        group=[x for x in rows if x['p']==p and x['blocs']==2]
        print(p,Counter(x['missed'] for x in group),{k:round(100*np.median([x[k] for x in group]),3) for k in ('size','within','across')})
    args.out.write_text(json.dumps(rows,indent=1,allow_nan=False))
