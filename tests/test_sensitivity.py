"""Checks of the sensitivity, response and offers analyses that need no raw output."""
import sys, tempfile, unittest
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'analysis'))
import offers, response, sensitivity as s


class Test(unittest.TestCase):
    def test_pairs(self):
        v = np.array([[1., 0], [-1., 0], [0., 0]])
        self.assertAlmostEqual(s.pairs(v)[1], 1 / 3)
        self.assertEqual(s.pairs(np.ones((400, 2)))[1], 0)

    def test_grid(self):
        v = np.repeat([[1., 0], [-1., 0]], [320, 80], axis=0)
        a, g = s.analyze(v)
        self.assertEqual(len(g), 27)
        self.assertTrue(all(r['strict'] and r['division'] for r in g))
        self.assertEqual(a['sizes'], '320+80')
        self.assertEqual(s.strict(2, .2, .95, .96, 95), True)
        self.assertEqual(s.strict(2, .2, .95, .96, 99), False)
        self.assertEqual(s.strict(3, .2, 1, 1, 90), False)

    def test_report(self):
        a, g = s.analyze(np.ones((400, 2)))
        rows = [(dict(group='n3', reach=20, p=.35, seed=i, initial=str(i), **a), g) for i in s.c.SEEDS]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'new'
            s.report(rows, out)
            self.assertEqual(len((out / 'cuts.csv').read_text().splitlines()), 28)
            self.assertIn('0.35', (out / 'table.md').read_text())
            with self.assertRaises(FileExistsError): s.report(rows, out)
        with self.assertRaises(ValueError): s.summarize(rows[:99])
        with self.assertRaises(ValueError): s.jobs({'n3': Path(__file__).parent})

    def test_overwritten(self):
        self.assertEqual(response.overwritten(1000, 100), (500, 900))
        self.assertEqual(response.overwritten(5, 4), (0, 1))
        self.assertEqual(response.overwritten(10, 10), (0, 0))

    def test_paired(self):
        r = offers.paired([0, 5, 6], [5, 6, 0])
        self.assertEqual(r['median'], 1)
        self.assertEqual([r['up'], r['equal'], r['down']], [2, 0, 1])
        r = offers.paired([0] * 100, [1] * 100, True)
        self.assertEqual(r['pp'], 100)
        self.assertAlmostEqual(r['ci95'][0], 91.4, places=1)
        self.assertEqual(r['ci95'][1], 100)

    def test_deposit(self):
        import json
        results = Path(s.c.RESULTS)
        cells = json.loads((results / 'response/response.json').read_text())['cells']
        self.assertEqual([(cells[p]['full'], cells[p]['divided'], cells[p]['strict']) for p in ('0.3', '0.35', '0.4', '0.45')],
                         [(96, 4, 0), (30, 70, 1), (0, 100, 0), (0, 100, 59)])
        arms = json.loads((results / 'offers/summary.json').read_text())['arms']
        self.assertEqual([arms[k]['returns'] for k in ('no_0.001', 'yes_0.001')], [514, 37870])


if __name__ == '__main__':
    unittest.main()
