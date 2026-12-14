import assert from 'node:assert/strict';
import {mkdtempSync, readFileSync, rmSync, statSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {test} from 'node:test';
import {gunzipSync} from 'node:zlib';
import {execFileSync} from 'node:child_process';
import {filename, parseOptions, run} from '../model/simulate.mjs';
import {Model, PARAMETERS} from '../model/model.mjs';

function scratch(t) {
  const dir = mkdtempSync(join(tmpdir(), 'pwp-revision-'));
  t.after(() => rmSync(dir, {recursive: true, force: true}));
  return dir;
}
const load = f => JSON.parse(gunzipSync(readFileSync(f)));

test('diagnostics preserve the trajectory and close turn and reception denominators', t => {
  const dir = scratch(t);
  for (const reply of ['yes', 'no']) {
    const args = ['--rounds', '2', '--reach', '20', '--seed', '40203', '--reply', reply, '--snapshots', '0,2', '--out', dir];
    const base = load(run(parseOptions(args)).file);
    const {configuration, diagnostics: [d], ...old} = load(run(parseOptions([...args, '--diagnostics', 'yes'])).file);
    assert.deepEqual(old, base);
    assert.equal(configuration.replyMode, 'weighted');
    assert.equal(d.turns, old.stats.messages);
    assert.equal(d.eligible + d.noAlternative, d.pending);
    assert.equal(d.replies + d.declined, d.eligible);
    assert.equal(d.replies, old.stats.replies);
    assert.equal(d.hearings, old.stats.hearings);
    assert.equal(d.rejections, old.stats.rejected);
    assert.ok(d.ties <= d.hearings && d.opposed <= d.replies);
    if (reply === 'no') assert.ok(d.eligible > 0 && d.declined === d.eligible);
  }
});

test('uniform mode selects only remembered alternatives on the same issue and consumes the rejection', () => {
  const n = PARAMETERS.memory + 1, issues = Array(n).fill('unrelated');
  issues[0] = issues[1] = issues[PARAMETERS.memory] = 'same';
  const vectors = new Float64Array(n).fill(1);
  vectors[0] = -1;
  const make = issues => new Model({vectors, k: 1, issues}, {seed: 40203, replyMode: 'uniform'});
  const model = make(issues), p = model.people[0];
  p.memory.set(Array.from({length: PARAMETERS.memory}, (_, i) => i));
  p.norm = PARAMETERS.memory;
  model.choice.next = () => .75;
  p.heard = PARAMETERS.memory;
  assert.deepEqual(model.choose(p), {statement: 1, replyTo: PARAMETERS.memory});
  assert.equal(p.heard, null);
  p.heard = 1;
  assert.deepEqual(model.choose(p), {statement: 0, replyTo: 1});
  const unique = make(issues.map((_, i) => i));
  unique.choice.next = () => .75;
  p.heard = 2;
  assert.deepEqual(unique.choose(p), {statement: Math.floor(.75 * PARAMETERS.memory), replyTo: null});
  assert.equal(p.heard, null);
});

test('new configurations have distinct paths and resume without overwriting', t => {
  const dir = scratch(t);
  const args = ['--out', dir, '--seed', '40009', '--rounds', '2', '--snapshots', '0,2', '--skip-existing', 'yes'];
  const uniform = [...args, '--reply-mode', 'uniform'];
  const names = [args, uniform, [...uniform, '--rounds', '3'], [...uniform, '--detail', '0'], [...uniform, '--catalog', 'neutral']]
    .map(config => filename(parseOptions(config)));
  assert.equal(new Set(names).size, names.length);
  assert.equal(run(parseOptions(uniform)).status, 'ran');
  const first = statSync(names[1], {bigint: true}).mtimeNs;
  assert.equal(run(parseOptions(uniform)).status, 'skipped');
  assert.equal(statSync(names[1], {bigint: true}).mtimeNs, first);
});

test('N1 is an explicit 100-seed grid, not part of the original batch', t => {
  const out = scratch(t), batch = join(import.meta.dirname, '../experiments/run_all.mjs');
  const invoke = (...args) => JSON.parse(execFileSync(process.execPath, [batch, '--dry-run', ...args], {encoding: 'utf8'}));
  assert.equal(invoke('--out', out).total, 5562);
  assert.throws(() => invoke('--group', 'n1'), /requires --out/);
  assert.equal(invoke('--group', 'n1', '--out', out).total, 100);
  assert.equal(invoke('--group', 'n1-reference', '--out', out).total, 200);
});

test('N3 probability gate draws once only on eligible turns and clears a declined reply', () => {
  const n = PARAMETERS.memory + 1, issues = Array.from({length: n}, (_, i) => i);
  issues[n - 1] = 0;
  const model = new Model({vectors: new Float64Array(n).fill(1), k: 1, issues}, {reach: 20, seed: 40203, replyProbability: .25});
  const p = model.people[0];
  p.memory.set(Array.from({length: PARAMETERS.memory}, (_, i) => i));
  let draws = 0;
  model.replyGate.next = () => (++draws === 1 ? .5 : .1);
  model.choice.next = () => .75;
  const memoryDraw = {statement: Math.floor(.75 * PARAMETERS.memory), replyTo: null};
  assert.deepEqual(model.choose(p), memoryDraw);  // no pending rejection
  p.heard = 1;
  assert.deepEqual(model.choose(p), memoryDraw);  // no same-issue alternative
  assert.equal(draws, 0);
  p.heard = n - 1;
  assert.deepEqual(model.choose(p), memoryDraw);  // eligible but declined
  assert.equal(p.heard, null);
  assert.equal(draws, 1);
  p.heard = n - 1;
  assert.deepEqual(model.choose(p), {statement: 0, replyTo: n - 1});
  assert.equal(draws, 2);
});

test('explicit probabilities zero and one reproduce the reference arms', t => {
  const dir = scratch(t);
  const args = ['--out', dir, '--seed', '40203', '--reach', '20', '--rounds', '2', '--snapshots', '0,2', '--diagnostics', 'yes'];
  for (const [p,reply] of [['0','no'],['1','yes']]) {
    const {configuration, reply: _r0, ...expected} = load(run(parseOptions([...args, '--reply', reply])).file);
    const {configuration: option, reply: _r1, ...actual} = load(run(parseOptions([...args, '--reply-probability', p])).file);
    assert.equal(option.replyProbability, Number(p));
    assert.deepEqual(actual, expected);
  }
  for (const probability of ['-0.01','1.01','nan']) assert.throws(() => parseOptions(['--reply-probability', probability]), /probability/i);
});

test('N3 requires an explicit destination and enumerates five probabilities for each main seed', t => {
  const out = scratch(t), batch = join(import.meta.dirname, '../experiments/run_all.mjs');
  const invoke = (...args) => JSON.parse(execFileSync(process.execPath, [batch, '--dry-run', ...args], {encoding: 'utf8', stdio: 'pipe'}));
  assert.throws(() => invoke('--group', 'n3'), /requires --out/);
  assert.equal(invoke('--group', 'n3', '--out', out).total, 500);
  assert.equal(invoke('--group', 'n3', '--out', out, '--seed', '40009').total, 5);
});

test('mixed audience fills local shortfalls without duplicates or the speaker', () => {
  const n = PARAMETERS.memory + 1;
  const model = new Model({vectors: new Float64Array(n).fill(1), k: 1, issues: Array(n).fill('topic')},
    {reach: 3, seed: 40203, listeners: 20, globalSlots: 5, reply: false});
  model.space.x.fill(2);
  model.space.y.fill(2);
  model.space.x.fill(0, 0, 9);
  model.space.y.fill(0, 0, 9);
  assert.equal(model.drawAudience(0), 20);
  assert.equal(model.localDrawn, 8);
  const chosen = [...model.ids.slice(0, 20)];
  assert.deepEqual(chosen.slice(0, 8).sort((a,b) => a-b), [1,2,3,4,5,6,7,8]);
  assert.equal(new Set(chosen).size, 20);
  assert.ok(chosen.every(i => i !== 0));
  for (const fill of [[0,0],[2,2]]) {
    model.space.x.fill(fill[0], 9);
    model.space.y.fill(fill[1], 9);
    assert.equal(model.drawAudience(0), 20);
    assert.equal(model.localDrawn, fill[0] ? 8 : 15);
  }
});

test('mixed-audience logs distinguish global slots from nonlocal listeners; zero slots preserve bytes', t => {
  const out = scratch(t);
  const args = ['--out', out, '--rounds', '2', '--reach', '3', '--seed', '40203', '--snapshots', '0,2'];
  const base = readFileSync(run(parseOptions(args)).file);
  assert.deepEqual(readFileSync(run(parseOptions([...args, '--global-slots', '0'])).file), base);
  const x = load(run(parseOptions([...args, '--global-slots', '5', '--diagnostics', 'yes'])).file);
  const [w] = x.audienceWindows;
  assert.equal(x.configuration.globalSlots, 5);
  assert.equal(w.localSlots + w.globalSlots, x.stats.hearings);
  assert.equal(w.localShortfall + w.turns * 5, w.globalSlots);
  assert.equal(w.globalNear + w.globalFar, w.globalSlots);
  assert.equal(w.localRejected + w.globalNearRejected + w.globalFarRejected, x.stats.rejected);
  assert.ok(w.globalNear > 0 && w.globalFar > 0 && w.distanceSumRadii > 0);
});

test('N4 is an isolated grid of two arms for every main seed', t => {
  const out = scratch(t), batch = join(import.meta.dirname, '../experiments/run_all.mjs');
  const invoke = (...args) => JSON.parse(execFileSync(process.execPath, [batch,'--dry-run',...args], {encoding:'utf8',stdio:'pipe'}));
  assert.throws(() => invoke('--group','n4'), /requires --out/);
  assert.equal(invoke('--group','n4','--out',out).total, 200);
  assert.equal(invoke('--group','n4','--out',out,'--seed','40009').total, 2);
});
