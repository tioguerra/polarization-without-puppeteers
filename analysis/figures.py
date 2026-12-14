"""Figures 2 to 9 of the article, at their printed size and with the font of the text (Computer Modern, via LaTeX).

Usage: python3 analysis/figures.py [figure numbers]
Reads results/measures/ and results/example.json; writes results/figures/Fig*.pdf.
"""
import collections, json, os, sys
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Circle
from common import DIRECTIONS, PARAMETERS_RADIUS, REACHES, RESULTS, blocs, outcome, values

WIDTH = 6.30   # inches: text width of the journal template
YES, NO, ACCEPT, REJECT = '#2a78d6', '#eb6834', '#008a17', '#6a4ce2'
INK, MUTED, GRID = '#0b0b0b', '#52514e', '#e1e0d9'
plt.rcParams.update({'text.usetex': True, 'text.latex.preamble': r'\usepackage[T1]{fontenc}\usepackage{amsmath}', 'font.family': 'serif',
                     'font.size': 8, 'axes.titlesize': 8, 'axes.labelsize': 8, 'xtick.labelsize': 7.5, 'ytick.labelsize': 7.5,
                     'legend.fontsize': 7.5, 'axes.titlelocation': 'left', 'axes.edgecolor': '#c3c2b7', 'text.color': INK,
                     'axes.labelcolor': INK, 'xtick.color': MUTED, 'ytick.color': MUTED})

measures = lambda folder: json.load(open(os.path.join(RESULTS, 'measures', folder + '.json')))
EXAMPLE = json.load(open(os.path.join(RESULTS, 'example.json')))
REACH_LABEL = 'Reach $R$ (conversation radii)'
COLOR = {0: '#655b62', 1: '#b9b8b0', 1.5: '#898781', 2: '#1c5cab', 2.5: '#6da7ec', 3: '#f2c879', 4: '#d98e2b'}
LABEL = {0: 'no recognized bloc', 1: 'one recognized bloc', 1.5: 'one bloc, partial coverage',
         2: 'two opposing blocs (polarized)', 2.5: 'two blocs, not opposing', 3: 'three blocs', 4: 'four or more'}
percent = matplotlib.ticker.FuncFormatter(lambda v, _: rf'{v:.0f}\%')


def condition(runs, reply, reach=None):
    return sorted([r for r in runs if r['reply'] == ('yes' if reply else 'no') and (reach is None or r['reach'] == reach)],
                  key=lambda r: r['seed'])


def clean(a, grid='y'):
    a.spines[['top', 'right']].set_visible(False)
    a.tick_params(length=0, pad=4)
    if grid:
        a.grid(axis=grid, color=GRID, lw=.7)
        a.set_axisbelow(True)


def figure(height, *shape, **kw):
    return plt.subplots(*shape, figsize=(WIDTH, height), layout='constrained', **kw)


def save(f, number):
    os.makedirs(os.path.join(RESULTS, 'figures'), exist_ok=True)
    f.savefig(os.path.join(RESULTS, 'figures', f'Fig{number}.pdf'), metadata={'CreationDate': None})
    plt.close(f)


def bottom_legend(f, handles, labels, columns, **kw):
    f.legend(handles, labels, loc='outside lower center', ncol=columns, frameon=False, handlelength=1.1, columnspacing=1.2, **kw)


def stack(a, groups, full=False, callouts=False):
    """Stacked bars with the outcomes of 100 communities, one bar per group of runs."""
    base = np.zeros(len(groups))
    small = [[] for _ in groups]
    code = lambda s: 1.5 if full and s['blocs'] == 1 and s['unassigned'] else outcome(s)
    categories = (2, 2.5, 3, 4, 1.5, 1, 0) if full else (2, 2.5, 3, 4, 1, 0)
    for j in categories:
        y = np.array([sum(code(state) == j for state in g) for g in groups])
        if not y.any() and j == 0:
            continue
        label = 'full consensus' if full and j == 1 else LABEL[j]
        a.bar(range(len(groups)), y, bottom=base, color=COLOR[j], width=.84, edgecolor='white', lw=.8, label=label)
        for i in np.flatnonzero(y >= 9):
            a.text(i, base[i] + y[i] / 2, y[i], ha='center', va='center', fontsize=6.5, color='white' if j == 2 else INK)
        if callouts:
            for i in np.flatnonzero((y > 0) & (y < 9)):
                small[i].append((base[i] + y[i] / 2, y[i]))
        base += y
    assert np.array_equal(base, [len(g) for g in groups])
    if callouts:
        assert len(groups) == 2
        for i, items in enumerate(small):
            side = -1 if i == 0 else 1
            top = 97
            for y, count in reversed(items):
                text_y = min(y, top)
                a.annotate(str(count), xy=(i + side * .42, y), xytext=(i + side * .68, text_y),
                           ha='center', va='center', fontsize=7, arrowprops={'arrowstyle': '-', 'lw': .65, 'color': MUTED})
                top = text_y - 8
        a.set_xlim(-.85, 1.85)
    clean(a, None)
    a.spines['left'].set_visible(False)
    a.set_ylim(0, 100)
    a.set_yticks([])


def band(a, x, data, color, marker='o'):
    """Median line with a band from the first to the third quartile."""
    q = np.percentile(np.array(data), [25, 50, 75], axis=1)
    a.fill_between(x, q[0], q[2], color=color, alpha=.18, lw=0)
    a.plot(x, q[1], color=color, lw=1.6, marker=marker, ms=4 if marker else 0, mec='white', mew=.8)


def reply_legend(f):
    lines = [Line2D([], [], color=c, marker=m, lw=1.6, ms=4, mec='white') for c, m in ((YES, 'o'), (NO, 's'))]
    bottom_legend(f, lines, ['with counterpoint', 'without counterpoint'], 2)


def fig2():   # one utterance
    people, utterance = EXAMPLE['start'], EXAMPLE['utterance']
    f, (a, b) = figure(2.75, 1, 2, width_ratios=[1, 1.35])
    xy = np.array([[p['x'], p['y']] for p in people])
    speaker = xy[utterance['speaker']]
    a.scatter(*xy.T, s=5, color='#c9c8c0', lw=0)
    for i, _, accepted in utterance['listeners']:
        color = ACCEPT if accepted else REJECT
        a.plot(*zip(speaker, xy[i]), color=color, lw=.5, alpha=.55)
        a.scatter(*xy[i], s=20, color=color, marker='o' if accepted else 's', edgecolor='white', lw=.5, zorder=3)
    a.scatter(*speaker, s=60, marker='*', color=INK, zorder=4)
    a.add_patch(Circle(speaker, PARAMETERS_RADIUS, fill=False, ec=INK, lw=.8, ls='--'))
    a.set(aspect='equal', xticks=[], yticks=[], xlim=(-.02, 2.02), ylim=(-.02, 2.02), xlabel='Social space')
    a.set_title("(a) Listeners of Ann's utterance")
    listeners = sorted(utterance['listeners'], key=lambda o: o[1])
    for k, (_, cosine, accepted) in enumerate(listeners):
        b.barh(k, cosine, color=ACCEPT if accepted else REJECT, height=.72)
    m = max(abs(o[1]) for o in listeners) * 1.15
    n = sum(1 for o in listeners if not o[2])
    b.axvline(0, color=INK, lw=.8)
    clean(b, 'x')
    b.spines['left'].set_visible(False)
    b.set(yticks=[], xlim=(-m, m), xlabel='Agreement between the opinion and the values of the listener')
    b.set_title('(b) Reaction of the 20 listeners')
    b.text(m * .07, n / 2 - .5, f'{n} reject it, try to step away,\nand may reply on the same issue', va='center')
    b.text(-m * .07, n + (len(listeners) - n) / 2 - .5, f'{len(listeners) - n} accept it,\nstep closer, and\nremember it', va='center', ha='right')
    save(f, 2)


def fig3():   # the same community in three conditions
    colors, markers, gray = ['#2a78d6', '#eb6834', '#1baf7a', '#4a3aa7'], ['o', 's', '^', 'D'], '#898781'
    panels = [('Start', EXAMPLE['start']), ('Short reach,\nwith counterpoint', EXAMPLE['snapshots']['short_reply']),
              ('Long reach,\nwith counterpoint', EXAMPLE['snapshots']['long_reply']),
              ('Long reach,\nwithout counterpoint', EXAMPLE['snapshots']['long_noreply'])]
    f, ax = figure(3.55, 2, 4)
    for k, (title, people) in enumerate(panels):
        v = values([p['m'] for p in people])
        label, n = blocs(v)
        plane = v @ DIRECTIONS.T
        xy = np.array([[p['x'], p['y']] for p in people])
        if k == 0:
            label = np.full(len(people), -1)
        elif n > 1:   # colours follow the direction of each bloc, so that they match across panels
            centres = [plane[label == g].mean(0) for g in range(n)]
            order = sorted(range(n), key=lambda g: np.arctan2(centres[g][1], centres[g][0]))
            label = np.array([order.index(g) if g >= 0 else -1 for g in label])
        for g in range(-1, n if k else 0):
            for a, z in ((ax[0, k], xy), (ax[1, k], plane)):
                a.scatter(*z[label == g].T, s=6, marker='o' if g < 0 else markers[g % 4], color=gray if g < 0 else colors[g % 4], lw=0, alpha=.85)
        ax[0, k].set_title(f'({"abcd"[k]}) {title}')
        a = ax[1, k]
        a.axhline(0, color='#c3c2b7', lw=.8, zorder=0)
        a.axvline(0, color='#c3c2b7', lw=.8, zorder=0)
        a.set(xlim=(-.85, .85), ylim=(-.85, .85))
        a.set_xticks([-.5, 0, .5], ['$-0.5$\norder', '0', '0.5\nfreedom'])
        a.set_yticks([-.5, 0, .5], ['$-0.5$', '0', '0.5'] if k == 0 else ['', '', ''])
        a.tick_params(length=2)
        ax[0, k].set(xlim=(-.04, 2.04), ylim=(-.04, 2.04), xticks=[], yticks=[])
        for a in ax[:, k]:
            a.set_aspect('equal')
    ax[0, 0].set_ylabel('Social space\n(social affinity)')
    ax[1, 0].set_ylabel('Values\n(market to redistribution)')
    save(f, 3)


def fig4():   # outcome against reach
    runs = measures('main')
    rows = measures('coverage_main')
    coverage = {(r['reach'], r['reply'], r['seed']):r for r in rows}
    assert len(coverage) == len(rows) == len(runs)
    def final(run):
        state = run['states']['3000']
        measured = coverage[run['reach'], run['reply'], run['seed']]
        assert measured['blocs'] == state['blocs']
        return {**state, 'unassigned': measured['unassigned']}
    f, ax = figure(2.6, 1, 2)
    for a, reply, title in ((ax[0], 1, '(a) With counterpoint'), (ax[1], 0, '(b) Without counterpoint')):
        stack(a, [[final(r) for r in condition(runs, reply, R)] for R in REACHES], full=True)
        a.set_yticks([0, 25, 50, 75, 100])
        a.set_xticks(range(len(REACHES)), REACHES)
        a.set_title(title)
        a.set_xlabel(REACH_LABEL)
    ax[0].set_ylabel('Communities (of 100)')
    handles = dict((t,h) for a in ax for h,t in zip(*a.get_legend_handles_labels()))
    bottom_legend(f, handles.values(), handles.keys(), 3)
    save(f, 4)


def fig5():   # outcome over time
    runs = measures('main')
    times = [10, 25, 50, 100, 250, 500, 1000, 2000, 3000]
    f, ax = figure(4.0, 2, 2)
    panels = ((1, 1, '(a) Short reach ($R=1$), with counterpoint'), (0, 1, '(b) Short reach ($R=1$), without counterpoint'),
              (1, 20, '(c) Long reach ($R=20$), with counterpoint'), (0, 20, '(d) Long reach ($R=20$), without counterpoint'))
    for a, (reply, R, title) in zip(ax.ravel(), panels):
        group = condition(runs, reply, R)
        stack(a, [[r['states'][str(t)] for r in group] for t in times])
        a.set_xticks(range(len(times)), [f'{t:,}' for t in times])
        a.set_title(title)
    for a in ax[1]:
        a.set_xlabel('Round')
    for a in ax[:, 0]:
        a.set_ylabel('Communities (of 100)')
    bottom_legend(f, *ax[0, 0].get_legend_handles_labels(), 3)
    save(f, 5)


def fig6():   # one person, with and without counterpoint
    i0, end = EXAMPLE['statement'], EXAMPLE['rounds']
    f, ax = figure(2.7, 1, 2, sharey=True)
    for a, key, title in ((ax[0], 'trail_noreply', '(a) Without counterpoint'), (ax[1], 'trail_reply', '(b) With counterpoint')):
        trail = [x for x in EXAMPLE[key] if x[0] < end * 400]
        for accepted, color, marker, label in ((False, REJECT, 's', 'rejected'), (True, ACCEPT, 'o', 'accepted')):
            w = [x for x in trail if (x[3] > 0) == accepted]
            a.scatter([x[0] / 400 for x in w], [x[2] for x in w], s=3, marker=marker, color=color, alpha=.3, lw=0, label=label, rasterized=True)
        one = [x for x in trail if x[1] == i0]
        a.plot([x[0] / 400 for x in one], [x[2] for x in one], color=INK, lw=.8, ls=(0, (4, 3)), zorder=4)
        for accepted in (True, False):
            w = [x for x in one if (x[3] > 0) == accepted]
            a.scatter([x[0] / 400 for x in w], [x[2] for x in w], s=22, marker='o' if accepted else 's', color=ACCEPT if accepted else REJECT,
                      edgecolor=INK, lw=.7, zorder=5)
        a.axhline(0, color=INK, lw=.8)
        clean(a)
        a.set(xlim=(0, end), ylim=(-1, 1), xlabel='Round')
        a.set_title(title)
    ax[0].set_ylabel('Agreement with the values\nof the listener when heard')
    handles, labels = ax[0].get_legend_handles_labels()
    bottom_legend(f, handles, labels, 2, markerscale=2.8)
    for h in f.legends[0].legend_handles:
        h.set_alpha(1)
    f.savefig(os.path.join(RESULTS, 'figures', 'Fig6.pdf'), dpi=600, metadata={'CreationDate': None})
    plt.close(f)


def fig7():   # change of values, rejections, and counterpoints
    runs = measures('main')
    f, ax = figure(2.6, 1, 3)
    x = range(len(REACHES))
    for reply, color, marker in ((1, YES, 'o'), (0, NO, 's')):
        group = [condition(runs, reply, R) for R in REACHES]
        band(ax[0], x, [[100 * r['changed_side'] for r in g] for g in group], color, marker)
        band(ax[1], x, [[100 * r['rejected_late'] for r in g] for g in group], color, marker)
    band(ax[2], x, [[100 * r['reply_share'] for r in condition(runs, 1, R)] for R in REACHES], YES)
    titles = ('(a) People with values\nopposed to the initial ones', '(b) Rejected receptions\n(late rounds)',
              '(c) Utterances that are\ncounterpoints')
    for a, title, top in zip(ax, titles, (60, 60, 100)):
        a.set_title(title)
        a.set_ylim(0, top)
        clean(a)
        a.spines['left'].set_visible(False)
        a.set_xticks(x, REACHES)
        a.yaxis.set_major_formatter(percent)
    ax[1].set_xlabel(REACH_LABEL)
    reply_legend(f)
    save(f, 7)


def fig8():   # issues and strength of the remembered statements
    runs = measures('main')
    f, (a, b) = figure(2.65, 1, 2, width_ratios=[1.25, 1])
    for reply, color, marker in ((1, YES, 'o'), (0, NO, 's')):
        share = 100 * np.sort(np.array([r['issue_share'] for r in condition(runs, reply, 20)]), 1)[:, ::-1]
        band(a, range(1, 41), share.T, color, None)
        band(b, range(len(REACHES)), [[r['strength'] for r in condition(runs, reply, R)] for R in REACHES], color, marker)
    a.axhline(2.5, color=MUTED, lw=.8, ls=':')
    clean(a)
    a.spines['left'].set_visible(False)
    a.set(xlabel='Issues, from most to least remembered', ylim=(0, None), xlim=(1, 40), xticks=[1, 10, 20, 30, 40])
    a.set_title('(a) Share of all memories per issue, $R=20$')
    a.yaxis.set_major_formatter(percent)
    b.axhline(1, color=MUTED, lw=.8, ls=':')
    clean(b)
    b.spines['left'].set_visible(False)
    b.set_xticks(range(len(REACHES)), REACHES)
    b.set_xlabel(REACH_LABEL)
    b.set_title('(b) Mean absolute score of remembered opinions')
    b.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: rf'{v:.1f}$\times$'))
    reply_legend(f)
    save(f, 8)


def fig9():   # everyone hears everything
    everyone, main = measures('everyone'), measures('main')
    f, (a, b) = figure(2.85, 1, 2, width_ratios=[1, 1.25])
    groups = [condition(everyone, 1), condition(everyone, 0)]
    stack(a, [[r['states']['3000'] for r in g] for g in groups], callouts=True)
    a.set_xticks([0, 1], ['with\ncounterpoint', 'without\ncounterpoint'])
    a.set_ylabel('Communities (of 100)')
    a.set_title('(a) Whole community listening')
    rows = [('Reach 20,\nwith counterpoint', condition(main, 1, 20), YES), ('399 listeners,\nwith counterpoint', groups[0], YES),
            ('399 listeners,\nwithout counterpoint', groups[1], NO)]
    jitter = np.random.default_rng(1)
    for k, (_, group, color) in enumerate(rows):
        v = [r['cosine_between_blocs'] for r in group if 'cosine_between_blocs' in r]
        b.scatter(v, k + jitter.uniform(-.22, .22, len(v)), s=9, color=color, alpha=.45, lw=0)
        b.plot([np.median(v)] * 2, [k - .36, k + .36], color=INK, lw=1.6)
    b.set_yticks(range(3), [r[0] for r in rows])
    b.invert_yaxis()
    clean(b, 'x')
    b.spines['left'].set_visible(False)
    b.set(xlim=(-1.02, .3), xlabel='Agreement between people of different blocs\n($-1$: exact opposites)')
    b.set_title('(b) Opposition between the two blocs')
    present = [(h, t) for h, t in zip(*a.get_legend_handles_labels()) if any(bar.get_height() > 0 for bar in h)]
    bottom_legend(f, *zip(*present), 4)
    save(f, 9)


if __name__ == '__main__':
    for number in sys.argv[1:] or '23456789':
        globals()['fig' + number]()
