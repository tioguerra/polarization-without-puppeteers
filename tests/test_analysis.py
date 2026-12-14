"""Optional integration tests. Use Python with the replication dependencies."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = ROOT / 'results'


class Analysis(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.results = self.root / 'results'
        # Run the unmodified analysis in this directory, never against the
        # tracked output tree. The catalog is only read.
        shutil.copytree(ROOT / 'analysis', self.root / 'analysis', ignore=shutil.ignore_patterns('__pycache__'))
        (self.root / 'catalog').symlink_to(ROOT / 'catalog', target_is_directory=True)

    def analyze(self, stage, *args):
        subprocess.run([sys.executable, '-B', str(self.root / 'analysis' / (stage + '.py')), *args],
                       cwd=self.root, check=True, stdout=subprocess.PIPE, text=True)

    def test_single_run_is_measured_outside_checkout(self):
        subprocess.run(['node', str(ROOT / 'model/simulate.mjs'), '--seed', '40203', '--reach', '20', '--rounds', '2',
                        '--detail', '0', '--out', str(self.results / 'raw/early')], check=True, capture_output=True)
        self.analyze('measure', '--jobs', '1', 'early')
        rows = json.loads((self.results / 'measures/early.json').read_text())
        self.assertEqual([d['seed'] for d in rows], [40203])
        self.assertGreater(rows[0]['weak']['0'], 0)

    def test_external_measurement_preserves_both_products_without_touching_references(self):
        raw, out = self.root / 'experiment', self.root / 'measured'
        subprocess.run(['node', str(ROOT / 'model/simulate.mjs'), '--seed', '40203', '--reach', '20', '--rounds', '2',
                        '--detail', '0', '--snapshots', '0,2', '--diagnostics', 'yes', '--out', str(raw / 'uniform')], check=True, capture_output=True)
        self.analyze('measure', '--raw', str(raw), '--out', str(out), '--jobs', '1', 'uniform')
        row, = json.loads((out / 'measures/uniform.json').read_text())
        self.assertGreater(row['weak']['0'], 0)
        self.assertIn('2', row['states'])
        self.assertEqual(row['diagnostics'][0]['turns'], 800)
        self.assertFalse((self.results / 'measures/uniform.json').exists())
        result = subprocess.run([sys.executable, '-B', str(self.root / 'analysis/measure.py'), '--raw', str(raw),
                                 '--jobs', '1', 'uniform'], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('--out is required with --raw', result.stderr)

    def test_rebuild_example_from_new_raw_runs(self):
        # No pre-existing example, no imported raw files. The original batch
        # omitted the second round required for utterance 421.
        for group, reach in [('main', '1'), ('main', '20'), ('narrative', '20')]:
            subprocess.run([str(ROOT / 'experiments/run_all.sh'), '--jobs', '2', '--out', str(self.results / 'raw'),
                            '--group', group, '--reach', reach, '--seed', '40203'], check=True, stdout=subprocess.PIPE)
        self.analyze('measure', 'narrative')
        self.assertEqual((self.results / 'example.json').read_bytes(), (ORIGINAL / 'example.json').read_bytes())

    def test_original_measures_reproduce_numbers_in_isolation(self):
        shutil.copytree(ORIGINAL / 'measures', self.results / 'measures')
        shutil.copyfile(ORIGINAL / 'example.json', self.results / 'example.json')
        revision = ORIGINAL / 'revision_numbers.json'
        if revision.is_file():
            shutil.copyfile(revision, self.results / revision.name)
        self.analyze('make_numbers')
        self.assertEqual(json.loads((self.results / 'numbers.json').read_text()),
                         json.loads((ORIGINAL / 'numbers.json').read_text()))
        for table in (ORIGINAL / 'tables').glob('*.tex'):
            self.assertEqual((self.results / 'tables' / table.name).read_bytes(), table.read_bytes())

    @unittest.skipUnless(shutil.which('latex'), 'Requires the LaTeX installation used by the article')
    def test_figures_are_written_outside_checkout(self):
        shutil.copytree(ORIGINAL / 'measures', self.results / 'measures')
        shutil.copyfile(ORIGINAL / 'example.json', self.results / 'example.json')
        self.analyze('figures')
        files = list((self.results / 'figures').glob('Fig*.pdf'))
        self.assertEqual(sorted(p.name for p in files), [f'Fig{i}.pdf' for i in range(2, 10)])
        self.assertTrue(all(p.stat().st_size > 0 for p in files))


if __name__ == '__main__':
    unittest.main()
