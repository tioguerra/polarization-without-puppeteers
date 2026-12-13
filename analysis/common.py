"""Catalog, definitions of Section 3.5 of the article, and helpers shared by the analysis scripts."""
import gzip, json, math, os
import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = os.path.join(ROOT, 'results')
DATA = os.path.join(ROOT, 'catalog', 'data')

PARAMETERS_RADIUS = .128   # conversation radius, as in model/model.mjs
REACHES = [1, 2, 3, 5, 7, 10, 20]
SNAPSHOTS = [10, 25, 50, 100, 250, 500, 1000, 1500, 2000, 2500, 3000]
SEEDS = [40009 + 97 * i for i in range(100)]
EXAMPLE_SEED = 40203

STATEMENTS = json.load(open(os.path.join(DATA, 'statements.json')))
PROPOSALS = json.load(open(os.path.join(DATA, 'proposals.json')))
FIELDS = json.load(open(os.path.join(DATA, 'score_passes.json')))['fields']
ISSUES = sorted(p['id'] for p in PROPOSALS)
ISSUE = np.array([ISSUES.index(s['issue']) for s in STATEMENTS])
SIDE = np.array([1 if s['side'] == 'for' else -1 for s in STATEMENTS])
SCORES = np.fromfile(os.path.join(DATA, 'scores.f64')).reshape(len(STATEMENTS), -1)


def _unit(x):
    return x / np.linalg.norm(x, axis=1)[:, None]


VECTORS = {'usual': _unit(SCORES - SCORES.mean(0)), 'neutral': np.fromfile(os.path.join(DATA, 'neutral.f64')).reshape(SCORES.shape)}
X = VECTORS['usual']

# The two main directions of the catalog: personal freedom (+) against order, redistribution (+) against free market.
DIRECTIONS = np.linalg.svd(X, full_matrices=False)[2][:2].copy()
DIRECTIONS[0] *= np.sign(DIRECTIONS[0][FIELDS.index('personal_freedom')])
DIRECTIONS[1] *= np.sign(DIRECTIONS[1][FIELDS.index('equality')])

# Issues used to label the position of a bloc: +1 when support for the proposal means personal freedom
# (or redistribution), -1 when it means order.
FREEDOM_ISSUES = {'abortion_on_request': 1, 'assisted_dying': 1, 'easier_divorce': 1, 'adoption_by_same_sex_couples': 1,
                  'legal_prostitution': 1, 'more_immigration': 1, 'welcome_to_refugees': 1, 'punishment_for_insulting_religion': -1,
                  'order_over_freedom_of_speech': -1, 'national_pride_in_schools': -1, 'mandatory_military_service': -1,
                  'death_penalty': -1, 'spanking_of_children': -1, 'religious_teaching_in_public_schools': -1, 'mothers_at_home': -1,
                  'surveillance_of_online_communication': -1}
ECONOMY_ISSUES = {'more_equal_incomes': 1, 'wealth_tax': 1, 'stronger_labor_unions': 1,
                  'state_ownership_of_major_industries': 1, 'universal_basic_income': 1}


def load(path):
    with gzip.open(path) as f:
        return json.load(f)


def values(memories, vectors=X):
    """Values of each person: mean vector of the statements in memory."""
    return vectors[np.asarray(memories)].mean(1)


def blocs(v):
    """Average-linkage clustering of values, cut at cosine 0.5; blocs have at least 5% of the people.
    Returns the bloc of each person (0 = largest, -1 = none) and the number of blocs."""
    u = _unit(v)
    d = 1 - np.clip(u @ u.T, -1, 1)
    np.fill_diagonal(d, 0)
    label = fcluster(linkage(squareform((d + d.T) / 2, checks=False), 'average'), .5, criterion='distance')
    size = np.bincount(label)
    large = [i for i in np.argsort(-size) if size[i] >= .05 * len(v)]
    return np.array([large.index(i) if i in large else -1 for i in label]), len(large)


def two_sides(v):
    """Split along the main direction of agreement: smaller side >= 20%, >= 95% of pairs agree within a side and
    >= 95% disagree across sides."""
    g = v @ v.T
    side = np.where(np.linalg.eigh(g)[1][:, -1] >= 0, 1, -1)
    same = side[:, None] == side[None]
    upper = np.triu(np.ones_like(same), 1)
    smaller = min((side > 0).mean(), (side < 0).mean())
    within = (g[upper & same] > 0).mean()
    across = (g[upper & ~same] < 0).mean() if smaller else 0.
    return bool(smaller >= .2 and within >= .95 and across >= .95)


def outcome(state):
    """1 consensus, 2 polarized, 2.5 two blocs without opposition, 3, 4 (four or more), 0 no bloc."""
    n = state['blocs']
    return (2 if state['two_sides'] else 2.5) if n == 2 else min(n, 4)


def positions(v):
    """'L' or 'O' (freedom or order) followed by 'R' or 'M' (redistribution or market) for a group of people."""
    accept = (v @ X.T > 0).mean(0)
    support = {name: accept[(ISSUE == i) & (SIDE > 0)].mean() - accept[(ISSUE == i) & (SIDE < 0)].mean()
               for i, name in enumerate(ISSUES)}
    score = lambda issues: np.mean([sign * support[name] for name, sign in issues.items()])
    return ('L' if score(FREEDOM_ISSUES) > 0 else 'O') + ('R' if score(ECONOMY_ISSUES) > 0 else 'M')


def wilson(k, n, z=1.96):
    """95% Wilson interval, in percent."""
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / 2 / n) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n) / d
    return 100 * (centre - half), 100 * (centre + half)
