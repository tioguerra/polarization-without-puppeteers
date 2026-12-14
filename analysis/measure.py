"""Measures every run in results/raw/ and writes results/measures/<folder>.json and results/example.json.

Usage: python3 analysis/measure.py [--raw INPUT --out OUTPUT] [--jobs 8] [folder ...]
"""
import argparse, glob, json, os, re
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import numpy as np
from common import (EXAMPLE_SEED, ISSUE, RESULTS, ROOT, SCORES, SIDE, VECTORS, X, blocs, load, positions, two_sides, values)

FOLDERS = ['main', 'everyone', 'gradual', 'neutral', 'still', 'listeners', 'long', 'early']
STRENGTH = np.abs(SCORES).mean(1)


def measure(path, weak_only=False):
    d = load(path)
    vectors = VECTORS[d['catalog']]
    m = {k: d[k] for k in ('listeners', 'reach', 'reply', 'movement', 'catalog', 'beta', 'seed', 'rounds')}

    if 'details' in d:   # share of receptions with weak agreement or disagreement, per round
        weak = {}
        for e in d['details']:
            weak.setdefault(e['utterance'] // 400, []).extend(c for _, c, _ in e['listeners'])
        m['weak'] = {r: round(float((np.abs(c) < .25).mean()), 4) for r, c in weak.items()}
    if weak_only:
        if 'weak' not in m:
            raise ValueError(f'Missing receptor details in {path}')
        return m

    states = {}
    for r, people in d['snapshots'].items():
        if r != '0':
            v = values([p['m'] for p in people], vectors)
            label, n = blocs(v)
            states[r] = {'blocs': n, 'two_sides': two_sides(v)}
    m['states'] = states

    # Resolve the final state explicitly (JSON ordering is not part of the format).
    memory = np.array([p['m'] for p in d['snapshots'][str(d['rounds'])]])
    v = values(memory, vectors)
    label, n = blocs(v)
    unit = lambda a: a / np.linalg.norm(a, axis=1)[:, None]
    if n == 2:
        u = unit(v)
        side = [(v[label == g].mean(0) @ vectors.T) > 0 for g in (0, 1)]
        m['cosine_between_blocs'] = float((u[label == 0] @ u[label == 1].T).mean())
        m['opposed_statements'] = float((side[0] != side[1]).mean())
    first = unit(values([p['m'] for p in d['snapshots']['0']], vectors))
    m['changed_side'] = round(float(((first * unit(v)).sum(1) < 0).mean()), 4)
    m['issue_share'] = (np.bincount(ISSUE[memory.ravel()], minlength=40) / memory.size).tolist()
    m['strength'] = float(STRENGTH[memory.ravel()].mean() / STRENGTH.mean())
    if d['catalog'] == 'usual':
        m['positions'] = sorted({positions(v[label == g]) for g in range(n)})
    m['hearings_per_utterance'] = d['stats']['hearings'] / d['stats']['messages']
    heard = np.array(d['heard']).reshape(-1, 2)
    m['rejected_late'] = float(np.mean((heard[:, 1] / heard[:, 0]).round(4)[-10:]))
    if 'cascade' in d:
        c = d['cascade']
        sizes = {int(k): n for k, n in c['sizes'].items()}
        m['reply_share'] = c['replies'] / c['utterances']
        m['cascade_mean'] = sum(k * n for k, n in sizes.items()) / sum(sizes.values())
        m['cascade_max'] = max(sizes)
    if 'configuration' in d:
        m['configuration'] = d['configuration']
    if 'diagnostics' in d:
        m['diagnostics'] = d['diagnostics']
        m['opposed_replies'] = d['opposedReplies']
        m['cascade_sizes'] = d.get('cascade', {}).get('sizes', {})
    return m


def example(raw):
    """Data of the community used in Figs. 1, 2, 3, and 6 and in Table 6."""
    s = EXAMPLE_SEED
    story = load(f'{raw}/narrative/R20_reply_s{s}.json.gz')
    silent = load(f'{raw}/narrative/R20_noreply_s{s}.json.gz')
    chain = [384, 421, 451, 462]   # four replies in a row, chosen for Fig. 1
    triples = np.array(story['first']).reshape(-1, 3)   # speaker, statement, parent
    details = {e['utterance']: e for e in story['details']}
    state = lambda name, r: load(f'{raw}/main/{name}_s{s}.json.gz')['snapshots'][r]
    return dict(seed=s, chain=chain, speakers=[int(triples[t, 0]) for t in chain], statements=[int(triples[t, 1]) for t in chain],
                parents=[int(triples[t, 2]) for t in chain], utterance=details[chain[0]], second_listeners=[o[0] for o in details[chain[1]]['listeners']],
                start=story['snapshots']['0'], person=218, statement=3876, rounds=300,
                trail_reply=story['trail'], trail_noreply=silent['trail'],
                snapshots={'short_reply': state('R1_reply', '3000'), 'long_reply': state('R20_reply', '3000'),
                           'long_noreply': state('R20_noreply', '3000')})


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('folders', nargs='*', default=FOLDERS + ['narrative'])
    ap.add_argument('--raw')
    ap.add_argument('--out')
    ap.add_argument('--jobs', type=int, default=8)
    a = ap.parse_args()
    if a.raw and (not a.out or os.path.realpath(a.out) == os.path.realpath(RESULTS)):
        ap.error('--out is required with --raw and must differ from the reference results directory')
    if any(not re.fullmatch(r'[A-Za-z0-9_-]+', folder) for folder in a.folders):
        ap.error('Invalid experiment folder name')
    raw = a.raw or os.path.join(ROOT, 'results', 'raw')
    out = a.out or RESULTS
    os.makedirs(os.path.join(out, 'measures'), exist_ok=True)
    for folder in a.folders:
        if folder == 'narrative':
            row = example(raw)
            with open(os.path.join(out, 'example.json'), 'w') as f:
                json.dump(row, f, separators=(',', ':'))
        else:
            paths = sorted(glob.glob(f'{raw}/{folder}/*.json.gz'))
            if not paths:
                ap.error(f'No runs found in {raw}/{folder}')
            with ProcessPoolExecutor(a.jobs) as ex:
                runs = list(ex.map(partial(measure, weak_only=folder == 'early'), paths, chunksize=4))
            with open(os.path.join(out, 'measures', folder + '.json'), 'w') as f:
                json.dump(runs, f, separators=(',', ':'))
            print(folder, len(runs), 'runs', flush=True)
