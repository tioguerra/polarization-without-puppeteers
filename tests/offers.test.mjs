import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync, readFileSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {gunzipSync} from 'node:zlib';
import {Model} from '../model/model.mjs';
import {parseOptions, run} from '../model/simulate.mjs';

test('outside offers follow the same schedule in both arms; a zero rate changes nothing', () => {
  const out = mkdtempSync(join(tmpdir(), 'offers-'));
  const sample = (reply, rate) => {
    const options = parseOptions(['--reach', '20', '--seed', '40009', '--reply', reply, '--rounds', '100', '--out', out, ...rate]);
    return JSON.parse(gunzipSync(readFileSync(run(options).file)));
  };
  try {
    const zero = sample('yes', []);
    assert.deepEqual(sample('yes', ['--renew', '0']), zero);
    const [a, b] = ['yes', 'no'].map(reply => sample(reply, ['--renew', '0.001']));
    assert.ok(a.offers.length > 0);
    assert.deepEqual(a.offers.map(x => x.slice(0, 3)), b.offers.map(x => x.slice(0, 3)));
    assert.equal(a.stats.messages, 40000);
    assert.equal(a.stats.hearings, 800000);
    assert.deepEqual(a.snapshots[0], zero.snapshots[0]);
  } finally { rmSync(out, {recursive: true}); }
});

test('an accepted offer counts as a return only for an issue nobody remembers, with no social side effects', () => {
  const data = {vectors: Float64Array.from({length: 122}, (_, i) => i === 121 ? -1 : 1), k: 1, issues: Array.from({length: 122}, (_, i) => i)};
  const m = new Model(data, {seed: 40009, reach: 20});
  for (const p of m.people) {
    p.memory.set(Array.from({length: 120}, (_, i) => i));
    p.knows.fill(0); p.knows.fill(1, 0, 120); m.rebuild(p);
  }
  const a = m.people[0];
  Object.assign(a, {heard: 8, source: 13, root: 4});
  const state = () => JSON.stringify([m.stats, m.rng, m.snapshot().map(({x, y}) => [x, y]), a.heard, a.source, a.root]);
  const before = state();
  assert.equal(m.offer(a, 121, .25, .1), 'rejected');
  assert.equal(m.offer(a, 1, .25, .1), 'known');
  assert.equal(m.offer(a, 120, .25, .1), 'return');
  assert.equal(a.memory[119], 120);
  assert.equal(a.knows[30], 0);
  assert.equal(m.offer(m.people[1], 120, .25, .1), 'learned');
  assert.equal(state(), before);
});
