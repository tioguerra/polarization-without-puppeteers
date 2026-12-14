"""Sensitivity of the round-3,000 classification to its cuts, and a continuous measure of opposition. Runs no simulations."""
import os, sys, argparse, csv, hashlib, json
from pathlib import Path
from collections import Counter, defaultdict
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','MKL_NUM_THREADS','BLIS_NUM_THREADS'):
    os.environ[k]='1'
import numpy as np
from scipy.cluster.hierarchy import linkage, fcluster
from scipy.spatial.distance import squareform
sys.path.insert(0,str(Path(__file__).resolve().parent))
import common as c
RESULTS=Path(c.RESULTS)


def pairs(v):
    norm=np.linalg.norm(v,axis=1)[:,None]
    u=np.divide(v,norm,out=np.zeros_like(v,dtype=float),where=norm!=0)
    cos=np.clip(u@u.T,-1,1)
    return cos,float(np.maximum(0,-cos[np.triu_indices(len(v),1)]).mean())


def strict(n,small,within,across,q):
    return int(n==2 and small>=.2 and within>=q/100 and across>=q/100)


def analyze(v):
    cos,opp=pairs(v)
    d=1-cos
    np.fill_diagonal(d,0)
    z=linkage(squareform((d+d.T)/2,checks=False),'average')
    gram=v@v.T
    side=np.linalg.eigh(gram)[1][:,-1]>=0
    small=min(side.mean(),(~side).mean())
    same=side[:,None]==side[None,:]
    upper=np.triu(np.ones_like(same),1)
    within=(gram[upper & same]>0).mean()
    across=(gram[upper & ~same]<0).mean() if small else 0.
    a=dict(opposition=opp,zero=int((np.linalg.norm(v,axis=1)==0).sum()),small=small,within=within,across=across)
    grid=[]
    for dist in (.4,.5,.6):
        sizes=np.sort(np.bincount(fcluster(z,dist,criterion='distance')))[::-1]
        for frac in (.025,.05,.1):
            kept=sizes[sizes>=frac*len(v)]
            n=len(kept)
            if (dist,frac)==(.5,.05):
                a.update(blocs=n,sizes='+'.join(map(str,kept)),outside=len(v)-sum(kept),
                         two_sides=bool(strict(2,small,within,across,95)),strict=strict(n,small,within,across,95))
            for q in (90,95,99):
                grid.append(dict(dist=dist,frac=frac,q=q,division=int(n>=2),strict=strict(n,small,within,across,q)))
    return a,grid



def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def process(job):
    group,path=job
    d=c.load(path)
    r,arm,seed=d['reach'],d['reply'],d['seed']
    cfg=d.get('configuration',{})
    cat='neutral' if group=='neutral' else 'usual'
    fixed=dict(listeners='20',movement='yes',catalog=cat,beta=None,rounds=3000,seed=seed,reply=arm,reach=r)
    if (any(d[k]!=v for k,v in fixed.items()) or arm not in ('yes','no') or seed not in c.SEEDS
            or r not in (c.REACHES if group=='main' else [20])):
        raise ValueError(path)
    p=float(arm=='yes')
    if group in ('n1-reference','n3'):
        if (any(cfg[k]!=v for k,v in fixed.items()) or cfg['replyMode']!='weighted'
                or any(k in cfg for k in ('globalSlots','mixedSlots','renew'))):
            raise ValueError(path)
        if group=='n3':
            p=cfg['replyProbability']
            if arm!='yes' or not 0<p<1: raise ValueError(path)
        elif 'replyProbability' in cfg: raise ValueError(path)
    elif cfg: raise ValueError(path)
    final=d['snapshots']['3000']
    mem=np.asarray([person['m'] for person in final])
    if mem.shape!=(400,120) or mem.dtype.kind not in 'iu' or mem.min()<0 or mem.max()>=len(c.X):
        raise ValueError(path)
    a,g=analyze(c.values(mem,c.VECTORS[cat]))
    row=dict(group=group,reach=r,p=p,seed=seed,**a,initial=digest(d['snapshots']['0']),final=digest(final),
             file=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    return row,g


def summarize(data):
    groups=defaultdict(list)
    for a,g in data: groups[a['group'],a['reach'],a['p']].append((a,g))
    if not groups: raise ValueError('No data')
    counts=[]
    summary=[]
    for (name,r,p),rows in sorted(groups.items()):
        if sorted(a['seed'] for a,g in rows)!=c.SEEDS: raise ValueError((name,r,p,'seeds'))
        key=dict(group=name,reach=r,p=p,n=len(rows))
        cells=[]
        for cut in zip(*(g for a,g in rows),strict=True):
            cells.append(dict(**key,**{k:cut[0][k] for k in ('dist','frac','q')},
                              division=sum(x['division'] for x in cut),strict=sum(x['strict'] for x in cut)))
        counts.extend(cells)
        opp=[a['opposition'] for a,g in rows]
        b=next(x for x in cells if (x['dist'],x['frac'],x['q'])==(.5,.05,95))
        stats=dict(**key,division=b['division'],strict=b['strict'],mean=np.mean(opp),median=np.median(opp),
                   q25=np.quantile(opp,.25),q75=np.quantile(opp,.75),full=sum(a['sizes']=='400' for a,g in rows))
        for metric,q in [('division',95),('strict',90),('strict',95),('strict',99)]:
            vals=[x[metric] for x in cells if x['q']==q]
            stats[f'{metric}{q}_min']=min(vals)
            stats[f'{metric}{q}_max']=max(vals)
        summary.append(stats)
    return counts,summary


def baseline(rows,measures):
    """Compare blocs and sides with the measures stored for the same runs."""
    ref={}
    for group in {a['group'] for a in rows}:
        for d in json.loads(Path(measures[group]).read_text()):
            p=d.get('configuration',{}).get('replyProbability',float(d['reply']=='yes'))
            ref[group,d['reach'],p,d['seed']]=d['states']['3000']
    for a in rows:
        key=a['group'],a['reach'],a['p'],a['seed']
        if ref[key]!=dict(blocs=a['blocs'],two_sides=a['two_sides']):
            raise ValueError((key,ref[key],a))


def validate(rows,counts,summary,measures):
    baseline(rows,measures)
    ref=json.loads((RESULTS/'revision_numbers.json').read_text())
    grids=ref['audit']['final_by_grid']
    expected={(g,int(r),float(p)) for key in grids for g,r in [key.split('/')] for p in (0,1)}
    expected.update(('n1-reference' if p in (0,1) else 'n3',20,p) for p in ref['n3']['levels'])
    if {(x['group'],x['reach'],x['p']) for x in summary}!=expected: raise ValueError('incomplete grid')
    main={(a['p'],a['seed']):a['final'] for a in rows if a['group']=='main' and a['reach']==20}
    for a in rows:
        if a['group']=='n1-reference' and main[a['p'],a['seed']]!=a['final']: raise ValueError(a)
    for x in counts:
        if x['group'] in ('main','neutral') and x['q']==95:
            refcell=grids[f"{x['group']}/{x['reach']}"][f"{x['dist']}/{x['frac']}"]
            arm='yes' if x['p'] else 'no'
            if (x['division'],x['strict'])!=(refcell['division'][arm],refcell['polarization'][arm]):
                raise ValueError(x)
    for x in summary:
        if x['group'] in ('n1-reference','n3'):
            refcell=ref['n3']['groups'][str(x['p'])]
            if (x['division'],x['strict'],x['full'])!=(refcell['division']['count'],refcell['polarization']['count'],refcell['classes']['full']):
                raise ValueError(x)


def write_csv(out,name,rows):
    with (out/name).open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def report(data,out,measures=None):
    counts,summary=summarize(data)
    rows=sorted((a for a,g in data),key=lambda a:(a['group'],a['reach'],a['p'],a['seed']))
    starts={}
    for a in rows:
        if starts.setdefault(a['seed'],a['initial'])!=a['initial']: raise ValueError(a['seed'])
    if measures: validate(rows,counts,summary,measures)
    out.mkdir()
    write_csv(out,'communities.csv',rows)
    write_csv(out,'cuts.csv',counts)
    write_csv(out,'summary.csv',summary)
    lines=['# Round 3,000, 100 communities per row','',
           'D counts divided communities and S strictly polarized ones. The D/S column uses the cut of the article. The next four columns give the extremes over the nine cuts. The last two summarize the continuous opposition over the 100 communities, including those in consensus.','',
           '| Group | R | p | D/S | D | S 90% | S 95% | S 99% | Mean | Median |',
           '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for x in sorted(summary,key=lambda x:({'main':0,'neutral':1}.get(x['group'],2),x['reach'],x['p'])):
        vals=[x['group'],x['reach'],x['p'],f"{x['division']}/{x['strict']}"]
        for k in ('division95','strict90','strict95','strict99'):
            lo,hi=x[k+'_min'],x[k+'_max']
            vals.append(str(lo) if lo==hi else f'{lo}–{hi}')
        vals.extend(f'{x[k]:.5f}' for k in ('mean','median'))
        lines.append('| '+' | '.join(map(str,vals))+' |')
    if measures:
        multi=[a for a in rows if a['group']=='neutral' and a['p']==1 and a['blocs']>=3]
        write_csv(out,'neutral_multi.csv',multi)
        lines.extend(['','The endpoints of n3 come from n1-reference. They repeat the final states of main at R = 20 and are not additional replicates.','',
                      'Artificial catalog with counterpoints, R = 20, cut of the article. Communities with three or more blocs.','',
                      '| Blocs | Communities |','|---:|---:|'])
        for n,num in sorted(Counter(x['blocs'] for x in multi).items()): lines.append(f'| {n} | {num} |')
    (out/'table.md').write_text('\n'.join(lines)+'\n')
    print(out,len(rows),'files,',len(counts),'cells,','validated against the stored results' if measures else 'no stored reference')


def jobs(folders):
    result=[]
    for group,folder in folders.items():
        files=sorted(Path(folder).glob('*.json.gz'))
        if not files: raise ValueError(f'No *.json.gz in {folder}')
        result.extend((group,path) for path in files)
    return result


if __name__=='__main__':
    from concurrent.futures import ProcessPoolExecutor
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path,help='new directory for the tables')
    parser.add_argument('--fine',type=Path,help='raw directory with intermediate reply probabilities only; no stored reference')
    parser.add_argument('--raw',nargs=4,type=Path,metavar=('MAIN','NEUTRAL','N1_REFERENCE','N3'),help='raw directories of the four groups')
    parser.add_argument('--measures',nargs=2,type=Path,metavar=('N1_REFERENCE_JSON','N3_JSON'),help='measures of n1-reference and n3 written by measure.py')
    args=parser.parse_args()
    if (args.fine is None)==(args.raw is None) or (args.raw is None)!=(args.measures is None):
        parser.error('Use either --fine, or --raw with --measures')
    if args.fine:
        folders,measures={'n3':args.fine},None
    else:
        folders=dict(zip(('main','neutral','n1-reference','n3'),args.raw))
        measures={'main':RESULTS/'measures/main.json','neutral':RESULTS/'measures/neutral.json',
                  'n1-reference':args.measures[0],'n3':args.measures[1]}
    with ProcessPoolExecutor(max_workers=2) as pool:
        data=list(pool.map(process,jobs(folders),chunksize=4))
    report(data,args.out,measures)
