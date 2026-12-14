"""Outside offers (group n6): final states and paired comparison with the runs without offers. Run without -O."""
import csv, gzip, hashlib, json, sys
from collections import Counter
from pathlib import Path
import numpy as np
from scipy.stats import beta

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ISSUE, SEEDS, SNAPSHOTS, blocs, values, two_sides

if not __debug__:
    raise RuntimeError('Assertions required')


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def measure(path):
    blob = path.read_bytes()
    d = json.loads(gzip.decompress(blob))
    seed, reply = d['seed'], d['reply']
    renewed = path.parent.name == 'n6'
    meta = dict(seed=seed, reply=reply, catalog='usual', beta=None, rounds=3000,
                movement='yes', reach=20, listeners='20')
    assert all(d[k] == v for k,v in meta.items())
    config = dict(**meta, schema=1, diagnostics=True, detail=[50,100], first=0,
                  person=-1, replyMode='weighted', snapshots=[0]+SNAPSHOTS)
    if renewed:
        config['renew'] = .001
    assert d['configuration'] == config and ('offers' in d) == renewed
    assert sorted(map(int,d['snapshots'])) == [0]+SNAPSHOTS
    assert all(len(s)==400 and all(len(p['m'])==120 for p in s) for s in d['snapshots'].values())
    assert [e['utterance'] for e in d['details']]==[r*400+i for r in (50,100) for i in range(400)]
    assert all(len(e['listeners'])==20 and -1<=e['parent']<e['utterance'] for e in d['details'])
    st, windows = d['stats'], d['diagnostics']
    assert len(windows)==30 and len(d['heard'])==60
    for i,w in enumerate(windows):
        assert (w['start'],w['end'],w['turns'])==(100*i,100*(i+1),40000)
        assert w['pending']==w['eligible']+w['noAlternative']
        assert w['eligible']==w['replies']+w['declined']
        assert [w['hearings'],w['rejections']]==d['heard'][2*i:2*i+2]
    assert st['messages']==1200000 and st['hearings']==st['accepted']+st['rejected']==24000000
    assert st['learned']<=st['accepted'] and sum(d['heard'][::2])==st['hearings']
    assert sum(d['heard'][1::2])==st['rejected'] and sum(w['replies'] for w in windows)==st['replies']
    c=d['cascade']
    assert c['utterances']==800000 and c['replies']==sum(w['replies'] for w in windows[10:])
    assert sum(c['sizes'].values())+c['replies']==800000
    offers=d.get('offers',[])
    outcomes=Counter()
    returned=set()
    last=-1
    for t,agent,statement,outcome in offers:
        assert last<t<1200000 and 0<=agent<400 and 0<=statement<4000
        assert outcome in ('rejected','known','learned','return')
        last=t
        outcomes[outcome]+=1
        if outcome=='return':
            returned.add(int(ISSUE[statement]))
    memory=np.array([p['m'] for p in d['snapshots']['3000']])
    assert memory.min()>=0 and memory.max()<4000 and (np.diff(np.sort(memory),axis=1)>0).all()
    counts=np.bincount(ISSUE[memory.ravel()],minlength=40).tolist()
    assert sum(counts)==48000
    v=values(memory)
    labels,n=blocs(v)
    missing=int((labels<0).sum())
    return dict(seed=seed, reply=reply, rate=.001 if renewed else 0, file=path.name,
                sha256=hashlib.sha256(blob).hexdigest(),initial=digest(d['snapshots']['0']),
                schedule=digest([x[:3] for x in offers]),counts=counts,absent=counts.count(0),
                present=40-counts.count(0),below_01pct=sum(k<48 for k in counts),
                top5=sum(sorted(counts)[-5:])*100/48000,blocs=n,unassigned=missing,
                division=int(n>=2),strict=int(n==2 and two_sides(v)),consensus=int(n==1 and not missing),
                offers=len(offers),rejected=outcomes['rejected'],known=outcomes['known'],
                learned=outcomes['learned']+outcomes['return'],returns=outcomes['return'],
                distinct_returns=len(returned),any_return=int(bool(returned)),social_learned=st['learned'])


def paired(a,b,binary=False):
    delta=np.asarray(b)-np.asarray(a)
    n=len(delta)
    up,down=int((delta>0).sum()),int((delta<0).sum())
    result=dict(up=up,down=down,equal=n-up-down)
    if binary:
        def cp(k):
            return (0 if not k else float(beta.ppf(.0125,k,n-k+1)),
                    1 if k==n else float(beta.ppf(.9875,k+1,n-k)))
        lo,hi=cp(up)
        l,h=cp(down)
        return dict(**result,pp=100*(up-down)/n,ci95=[100*(lo-h),100*(hi-l)])
    draws=np.random.default_rng(6001).choice(delta,size=(10000,n))
    interval=np.quantile(np.median(draws,axis=1),[.025,.975])
    return dict(**result,median=float(np.median(delta)),ci95=interval.tolist())


BINARY=['division','strict','consensus','any_return']
EVENTS=['offers','known','rejected','learned','returns','distinct_returns','social_learned']
METRICS=['present','absent','below_01pct','top5']+EVENTS


def summarize(rows,seeds,measures):
    ref=json.loads(Path(measures).read_bytes())
    archived={(x['seed'],x['reply']):x for x in ref}
    assert len(archived)==len(ref)==200
    index={(x['seed'],x['reply'],x['rate']):x for x in rows}
    assert len(index)==len(rows)==4*len(seeds)
    assert set(index)=={(s,r,p) for s in seeds for r in ('no','yes') for p in (0,.001)}
    for seed in seeds:
        assert len({index[seed,r,p]['initial'] for r in ('no','yes') for p in (0,.001)})==1
        assert index[seed,'yes',.001]['schedule']==index[seed,'no',.001]['schedule']
        for reply in ('no','yes'):
            refrow=archived[seed,reply]
            x=index[seed,reply,0]
            state=refrow['states']['3000']
            assert state['blocs']==x['blocs'] and (state['blocs']==2 and state['two_sides'])==x['strict']
            assert refrow['issue_share']==[k/48000 for k in x['counts']]
    arms={}
    blocks={}
    for reply in ('no','yes'):
        for rate in (0,.001):
            name=f'{reply}_{rate}'
            group=[index[s,reply,rate] for s in seeds]
            blocks[name]=group
            arms[name]=dict(n=len(group),**{k:sum(x[k] for x in group) for k in BINARY+EVENTS},
                partial=sum(x['blocs']==1 and x['unassigned']>0 for x in group),
                none=sum(x['blocs']==0 for x in group),lost_any=sum(x['absent']>0 for x in group),
                medians={k:float(np.median([x[k] for x in group])) for k in METRICS})
            assert arms[name]['offers']==sum(arms[name][k] for k in ['rejected','known','learned'])
            assert sum(arms[name][k] for k in ['partial','none','consensus','division'])==len(group)
    pairs=[]
    contrasts={}
    for a,b in [('no_0','no_0.001'),('yes_0','yes_0.001'),('no_0','yes_0'),('no_0.001','yes_0.001')]:
        name=b+' minus '+a
        contrasts[name]={k:paired([x[k] for x in blocks[a]],[x[k] for x in blocks[b]],k in BINARY)
                         for k in METRICS+BINARY}
        for x,y in zip(blocks[a],blocks[b],strict=True):
            assert x['seed']==y['seed']
            pairs.append(dict(seed=x['seed'],contrast=name,**{k:y[k]-x[k] for k in METRICS+BINARY}))
    return dict(arms=arms,contrasts=contrasts),pairs


def report(reference,measures,raw,out,seeds=SEEDS):
    rows=[]
    for folder in (reference,raw):
        paths=sorted(folder.glob('*.json.gz'))
        if seeds!=SEEDS:
            paths=[p for p in paths if any(f'_s{s}_' in p.name for s in seeds)]
        assert len(paths)==2*len(seeds), (folder,len(paths))
        rows.extend(map(measure,paths))
    summary,pairs=summarize(rows,seeds,measures)
    out.mkdir(exist_ok=True)
    for name,data in [('runs',rows),('pairs',pairs)]:
        with (out/(name+'.csv')).open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(data[0]))
            writer.writeheader()
            writer.writerows(data)
    (out/'summary.json').write_text(json.dumps(summary,indent=2,allow_nan=False)+'\n')
    print(len(rows),'runs;',len(pairs),'paired contrasts;',len(seeds),'matched initial states and schedules')


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference',type=Path,help='raw directory of the n1-reference group')
    parser.add_argument('measures',type=Path,help='n1-reference.json written by measure.py')
    parser.add_argument('raw',type=Path,help='raw directory of the n6 group; its name must be n6')
    parser.add_argument('out',type=Path)
    args=parser.parse_args()
    report(args.reference,args.measures,args.raw,args.out)
