"""Every number and table of the article and of Online Resource 1.

Usage: python3 analysis/make_numbers.py
Reads results/measures/ and results/example.json; writes results/numbers.json and results/tables/*.tex.
Keys of numbers.json: "com" = with counterpoint, "sem" = without, "R20" = reach 20, "r100" = at round 100.
"""
import collections, json, os, re
import numpy as np
from common import (DIRECTIONS, ISSUE, ISSUES, PROPOSALS, REACHES, RESULTS, SEEDS, SIDE, SNAPSHOTS, STATEMENTS, FIELDS, X,
                    blocs, outcome, values, wilson)

measures = lambda folder: json.load(open(os.path.join(RESULTS, 'measures', folder + '.json')))
MAIN, EVERYONE, GRADUAL, NEUTRAL, STILL, LISTENERS, LONG, EARLY = map(measures,
    ['main', 'everyone', 'gradual', 'neutral', 'still', 'listeners', 'long', 'early'])
EXAMPLE = json.load(open(os.path.join(RESULTS, 'example.json')))
N = {}   # numbers
TABLES = os.path.join(RESULTS, 'tables')
os.makedirs(TABLES, exist_ok=True)


def select(runs, reply, reach=None, listeners=None, beta=None):
    """Runs of one condition, in the order of the seeds."""
    out = [r for r in runs if r['reply'] == ('yes' if reply else 'no') and (reach is None or r['reach'] == reach)
           and (listeners is None or str(r['listeners']) == str(listeners)) and r['beta'] == beta]
    assert out, (reply, reach, listeners, beta)
    return sorted(out, key=lambda r: r['seed'])


median = lambda v: float(np.median(v))
percent = lambda v: f'{100 * v:.0f}'
minus = lambda text: text.replace('-', '$-$')
state = lambda run, r=None: run['states'][str(run['rounds'] if r is None else r)]


def count(runs, r=None):
    """Runs by outcome: consensus, polarized, two blocs without opposition, three, four or more."""
    c = collections.Counter(outcome(state(x, r)) for x in runs)
    q = dict(um=c[1], dois=c[2], naoop=c[2.5], tres=c[3], quatro=c[4], n=sum(c.values()))
    return dict(q, varios=q['tres'] + q['quatro'], doisblocos=q['dois'] + q['naoop'])


interval = lambda k, n: '{:.0f}--{:.0f}'.format(*wilson(k, n))


def cosine(runs):
    v = [x['cosine_between_blocs'] for x in runs if 'cosine_between_blocs' in x]
    return minus(f'{median(v):.2f}') if v else '--'


def rejected(runs):
    return f"{100 * median([x['rejected_late'] for x in runs]):.0f}"


def top5(runs):
    return percent(median(np.sort([x['issue_share'] for x in runs], 1)[:, -5:].sum(1)))


def escape(text):
    text = text.replace('&', r'\&').replace('%', r'\%').replace('$', r'\$')
    return re.sub(r"(^|\s)'", r'\1`', text)


def table(name, rows):
    open(os.path.join(TABLES, name + '.tex'), 'w').write('\n'.join(' & '.join(map(str, row)) + r' \\' for row in rows) + '\n')


def outcomes_table(name, rows):
    """rows: (labels, runs with counterpoint, runs without)."""
    cells = lambda q: [q['dois'], q['um'], q['naoop'], q['varios']]
    table(name, [list(label) + cells(count(*a)) + cells(count(*b)) for label, a, b in rows])


# ---- main experiment ----
main = {(c, R): select(MAIN, c == 'com', R) for c in ('com', 'sem') for R in REACHES}
for (c, R), runs in main.items():
    assert [x['seed'] for x in runs] == SEEDS
    for r in SNAPSHOTS[1:]:
        for key, v in count(runs, r).items():
            if key != 'n':
                N[f'{c}.R{R}' + ('' if r == 3000 else f'.r{r}') + f'.{key}'] = v
    q = count(runs)
    N[f'{c}.R{R}.ic.dois'], N[f'{c}.R{R}.ic.um'] = interval(q['dois'], q['n']), interval(q['um'], q['n'])
    N[f'{c}.R{R}.cos'] = cosine(runs)
    N[f'mud.{c}.R{R}'] = f"{100 * median([x['changed_side'] for x in runs]):.0f}"
    N[f'rec.{c}.R{R}'] = rejected(runs)
    N[f'rep.{c}.R{R}'] = percent(median([x['reply_share'] for x in runs]))
    N[f'ouv.{c}.R{R}'] = f"{median([x['hearings_per_utterance'] for x in runs]):.0f}"
N['rec.sem.R20'] = f"{1000 * median([x['rejected_late'] for x in main['sem', 20]]):.1f}"
for R in REACHES:
    runs = main['com', R]
    N[f'casc.R{R}.media'] = f"{median([x['cascade_mean'] for x in runs]):.{0 if R == 20 else 1}f}"
    N[f'casc.R{R}.maior'] = f"{round(median([x['cascade_max'] for x in runs]), -2):.0f}"
times = [N[f'com.R20.r{r}.dois'] for r in SNAPSHOTS[1:-1]] + [N['com.R20.dois']]
N['faixa.com20.min'], N['faixa.com20.max'] = min(times), max(times)

# issues and strength of the remembered statements
for c in ('com', 'sem'):
    share = np.array([x['issue_share'] for x in main[c, 20]])
    N[f'top5.{c}'] = top5(main[c, 20])
    N[f'some.{c}'] = f"{median((share < .001).sum(1)):.0f}"
    N[f'forca.{c}'] = f"{abs(100 * (median([x['strength'] for x in main[c, 20]]) - 1)):.0f}"
N['pautas.diferentes'] = len({int(np.argmax(x['issue_share'])) for x in main['com', 20]})

# combinations of positions held by the blocs
polarized = [x for x in main['com', 20] if outcome(state(x)) == 2]
combos = collections.Counter('_'.join(x['positions']) for x in polarized)
assert set(combos) <= {'LR_OM', 'LM_OM', 'LM_OR', 'LR_OR'}
for k in ('LR_OM', 'LM_OM', 'LM_OR', 'LR_OR'):
    N[f'comb.{k}'] = combos[k]
N['comb.com1.quatro'] = sum(len(x['positions']) == 4 for x in main['com', 1])
N['cons.OM'] = sum(x['positions'] == ['OM'] for x in main['sem', 20])
N['opostas.com'] = percent(median([x['opposed_statements'] for x in polarized]))

# share of weak agreement in the first rounds
for c in ('com', 'sem'):
    for r in ('50', '100'):
        N[f'meio.{c}.r{r}'] = f"{100 * median([x['weak'][r] for x in select(EARLY, c == 'com', 20)]):.0f}"

# ---- whole community ----
for c, short in (('com', 'tcom'), ('sem', 'tsem')):
    runs = select(EVERYONE, c == 'com')
    q = count(runs)
    N.update({f'{short}.{k}': v for k, v in q.items()})
    N[f'{short}.ic.dois'], N[f'{short}.cos'] = interval(q['dois'], q['n']), cosine(runs)
    N[f'{short}.r100.dois'] = count(runs, 100)['dois']
    N[f'{short}.rec'], N[f'{short}.top5'] = rejected(runs), top5(runs)

# ---- Online Resource 1 ----
for c in ('com', 'sem'):
    for R in (1, 20):
        runs = select(LONG, c == 'com', R)
        N[f'longo.{c}.R{R}.muda'] = sum(state(x, 3000)['blocs'] != state(x, 10000)['blocs'] for x in runs)
N['s.parado.com2.min'] = min(count(select(STILL, True, R))['dois'] for R in (2, 3, 5, 7, 10, 20))
q = count(select(NEUTRAL, True, 20))
N['com2.neutro.tres'], N['com2.neutro.dois'] = q['varios'], q['dois']
for L in (10, 40):
    N[f's.ouv{L}.R7'] = count(select(LISTENERS, True, 7, L))['dois']

outcomes_table('neutral', [([R], (select(NEUTRAL, True, R),), (select(NEUTRAL, False, R),)) for R in REACHES])
outcomes_table('still', [([R], (select(STILL, True, R),), (select(STILL, False, R),)) for R in REACHES])
outcomes_table('listeners', [([L, R], (select(LISTENERS, True, R, L),), (select(LISTENERS, False, R, L),))
                             for L in (10, 40) for R in REACHES])
outcomes_table('long', [([R, f'{r:,}'], (select(LONG, True, R), r), (select(LONG, False, R), r))
                        for R in (1, 20) for r in (3000, 5000, 7500, 10000)])
outcomes_table('gradual', [([b, R], (select(GRADUAL, True, R, beta=b),), (select(GRADUAL, False, R, beta=b),))
                           for b in (5, 10, 20, 40) for R in (1, 20)])
table('main_intervals', [[R] + [f"{N[f'{c}.R{R}.{k}']} ({N[f'{c}.R{R}.ic.{k}']})" for c in ('com', 'sem') for k in ('dois', 'um')]
                         for R in REACHES])

# ---- catalog ----
N['cat.campos'] = len(FIELDS)
N['cat.opostas'] = percent(np.mean([((X[(ISSUE == i) & (SIDE > 0)] @ X[(ISSUE == i) & (SIDE < 0)].T) < 0).mean() for i in range(40)]))
projected = X @ DIRECTIONS.T
text = {p['id']: p['text'] for p in PROPOSALS}
signed = lambda v: f'{v:+.2f}'.replace('-', '$-$').replace('+', '$+$')
table('proposals', [[escape(text[name])] + [signed(projected[(ISSUE == i) & (SIDE == s), j].mean()) for j in (0, 1) for s in (1, -1)]
                    for i, name in enumerate(ISSUES)])
groups = collections.defaultdict(list)   # issues by the direction in which the two sides differ most
for i, name in enumerate(ISSUES):
    d = projected[(ISSUE == i) & (SIDE > 0)].mean(0) - projected[(ISSUE == i) & (SIDE < 0)].mean(0)
    j = int(abs(d).argmax())
    groups['none' if abs(d[j]) < .4 else (j, bool(d[j] > 0))].append(name)
NAMES = {p['id']: p['id'].replace('_', ' ').replace('same sex', 'same-sex').replace('self defense', 'self-defense') for p in PROPOSALS}
table('issues', [[title, ', '.join(f'\\issue{{{NAMES[x]}}}' for x in sorted(groups[g], key=NAMES.get))] for g, title in
                 (((0, True), 'Personal freedom'), ((0, False), 'Order'), ((1, True), 'Redistribution'), ((1, False), 'Free market'),
                  ('none', 'None of the above'))])

# ---- the example community (Figs. 1 and 6, Table 6) ----
chain, u = EXAMPLE['chain'], EXAMPLE['utterance']
assert EXAMPLE['parents'][1:] == chain[:-1] and EXAMPLE['parents'][0] < 0 and len(set(EXAMPLE['speakers'])) == 4
N['f1.aceitam'] = sum(o[2] > 0 for o in u['listeners'])
N['f1.rejeitam'] = sum(o[2] == 0 for o in u['listeners'])
N['cadeia.annouve'] = '' if EXAMPLE['speakers'][0] in EXAMPLE['second_listeners'] else 'not'
heard = [x for x in EXAMPLE['trail_noreply'] if x[1] == EXAMPLE['statement']]
N['fig6.frase'] = escape(STATEMENTS[EXAMPLE['statement']]['text'])
N['fig6.aceita'] = f"{next(x[0] for x in heard if x[3] > 0) / 400:.0f}"
N['fig6.rodadas'] = EXAMPLE['rounds']
table('exchange', [[r'\textbf{%s}' % name, escape(STATEMENTS[i]['text'])] for name, i in zip(('Ann', 'Bob', 'Carla', 'Dan'), EXAMPLE['statements'])])

memory = np.array([p['m'] for p in EXAMPLE['snapshots']['long_reply']])
label, _ = blocs(values(memory))
share = np.bincount(ISSUE[memory.ravel()], minlength=40) / memory.size
# For each of the five most remembered issues, one of the five most remembered statements of each bloc.
SHOWN = [('legal_prostitution', 'Legal prostitution', 2590, 2506), ('mothers_at_home', 'Mothers at home', 1530, 1568),
         ('surveillance_of_online_communication', 'Surveillance of online communication', 3833, 3870),
         ('protests_that_block_roads', 'Protests that block roads', 2670, 2645), ('easier_divorce', 'Easier divorce', 466, 421)]
assert [ISSUES[i] for i in np.argsort(-share)[:5]] == [s[0] for s in SHOWN]
N['bl.n0'], N['bl.n1'] = int((label == 0).sum()), int((label == 1).sum())
cohesion, rows = [], []
for name, title, *chosen in SHOWN:
    for g, i in enumerate(chosen):
        times = np.bincount(memory[label == g].ravel(), minlength=len(STATEMENTS)) * (ISSUE == ISSUES.index(name))
        assert i in np.argsort(-times)[:5]
        cohesion.append((times * (SIDE == SIDE[i])).sum() / times.sum())
    def quote(i):
        t = STATEMENTS[i]['text']
        if i == 3833:
            t = t.split(' Once it exists')[0] + ' [...]'
        return (r'\textbf{In favor.} ' if SIDE[i] > 0 else r'\textbf{Against.} ') + escape(t)
    rows.append([f'\\issue{{{title}}} ({100 * share[ISSUES.index(name)]:.0f}\\%)'] + [quote(i) for i in chosen])
N['bl.coesao'] = int(100 * min(cohesion))
table('blocs', rows)

revision = os.path.join(RESULTS, 'revision_numbers.json')
if os.path.exists(revision):
    with open(revision) as f:
        N['revision'] = json.load(f)
json.dump(N, open(os.path.join(RESULTS, 'numbers.json'), 'w'), indent=0, sort_keys=True)
print(len(N), 'keys')
