import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {existsSync, mkdtempSync, readFileSync, readdirSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {test} from 'node:test';
import {filename} from '../model/simulate.mjs';

const root = join(import.meta.dirname, '..');
const script = join(root, 'experiments/run_all.sh');
const runner = join(root, 'experiments/run_all.mjs');
const launch = args => execFileSync(script, args, {encoding: 'utf8', stdio: 'pipe'});

function scratch(t) {
  const dir = mkdtempSync(join(tmpdir(), 'pwp-batch-'));
  t.after(() => rmSync(dir, {recursive: true, force: true}));
  return dir;
}

function key(group, o) {
  return JSON.stringify([group, o.seed, o.listeners === 'all' ? null : o.reach, o.reply,
    o.listeners, o.movement, o.catalog, o.beta, o.rounds]);
}

test('the original batch command covers each archived run and the corrected example once', async t => {
  assert.ok(existsSync(runner), 'missing the pooled scheduler');
  const out = scratch(t);
  const plan = JSON.parse(launch(['--dry-run', '--out', out]));
  assert.deepEqual(readdirSync(out), []);
  const {experiments} = await import('../experiments/run_all.mjs');
  const expected = new Set(), files = new Set();
  const dir = join(root, 'results/measures');
  // Coverage is measured again from the main runs, not a separate grid.
  for (const name of readdirSync(dir).filter(n => n.endsWith('.json') && n !== 'coverage_main.json')) {
    const group = name.slice(0, -5), rows = JSON.parse(readFileSync(join(dir, name)));
    for (const row of rows) expected.add(key(group, row));
    assert.equal(plan.groups[group], rows.length);
  }
  const narrative = [];
  for (const {group, options: o} of experiments()) {
    assert.equal(o.out, join(root, 'results/raw', group));
    assert.equal(o['skip-existing'], 'yes');
    if (group === 'narrative') {
      narrative.push([o.seed, o.reach, o.reply, o.person, o.first, [...o.detail]]);
    } else assert.ok(expected.delete(key(group, o)), `extra or duplicate run: ${key(group, o)}`);
    files.add(filename(o));
  }
  assert.equal(expected.size, 0);
  assert.deepEqual(narrative, [[40203, 20, 'yes', 218, 200, [0, 1]], [40203, 20, 'no', 218, 0, []]]);
  assert.equal(files.size, 5562);
  assert.equal(plan.total, files.size);
});

test('filtered jobs are deterministic with one or two workers and resume cleanly', t => {
  assert.ok(existsSync(runner), 'missing the pooled scheduler');
  const root = scratch(t);
  const args = ['--group', 'early', '--seed', '40203', '--reach', '20'];
  const batchRun = (folder, jobs) => {
    const log = launch([...args, '--out', join(root, folder), '--jobs', String(jobs)]);
    return JSON.parse(log.trim().split('\n').at(-1));
  };
  assert.equal(batchRun('parallel', 2).ran, 2);
  const plan = JSON.parse(launch([...args, '--out', join(root, 'parallel'), '--dry-run']));
  assert.deepEqual(plan.byFilename, {present: 2, pending: 0});
  assert.equal(batchRun('parallel', 1).skipped, 2);
  assert.equal(batchRun('serial', 1).ran, 2);
  for (const file of ['R20_reply_s40203.json.gz', 'R20_noreply_s40203.json.gz']) {
    const get = folder => readFileSync(join(root, folder, 'early', file));
    assert.ok(get('parallel').equals(get('serial')));
  }
  assert.throws(() => launch(['--dry-run', '--jobs', '0']), /jobs/);
  assert.throws(() => launch(['--dry-run', '--group', 'unknown']), /No runs/);
});
