import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {mkdtempSync, readFileSync, readdirSync, rmSync, statSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {test} from 'node:test';
import {gunzipSync} from 'node:zlib';

const simulate = join(import.meta.dirname, '../model/simulate.mjs');
const invoke = args => execFileSync(process.execPath, [simulate, ...args], {stdio: 'pipe', encoding: 'utf8'});

function scratch(t) {
  const dir = mkdtempSync(join(tmpdir(), 'pwp-test-'));
  t.after(() => rmSync(dir, {recursive: true, force: true}));
  return dir;
}

test('resume keeps compatible files and rejects a different catalog with the same name', t => {
  const dir = scratch(t);
  const args = ['--rounds', '2', '--seed', '40203', '--skip-existing', 'yes', '--out', dir];
  invoke(args);
  const file = join(dir, 'R1_reply_s40203.json.gz');
  const before = statSync(file, {bigint: true});
  invoke(args);
  assert.equal(statSync(file, {bigint: true}).mtimeNs, before.mtimeNs);
  assert.throws(() => invoke([...args, '--catalog', 'neutral']), /incompatible/i);
  assert.deepEqual(readdirSync(dir), ['R1_reply_s40203.json.gz']);
});

test('a legacy narrative gets the missing second round without changing the trajectory', t => {
  const dir = scratch(t);
  const args = ['--reach', '20', '--seed', '40203', '--rounds', '2', '--first', '200', '--person', '218',
    '--snapshots', '0,2', '--out', dir, '--skip-existing', 'yes', '--detail'];
  const file = join(dir, 'R20_reply_s40203.json.gz');
  const load = () => JSON.parse(gunzipSync(readFileSync(file)));
  invoke([...args, '0']);
  const old = load();
  assert.equal(old.details.length, 400);
  invoke([...args, '0,1']);
  const updated = load();
  assert.equal(updated.details.length, 800);
  assert.equal(updated.details[421].parent, 384);
  assert.deepEqual({...updated, details: updated.details.slice(0, 400)}, old);
});

test('invalid single-run options are rejected before writing output', t => {
  const out = scratch(t);
  assert.throws(() => invoke(['--out', out, '--rounds', '0', '--movement', 'invalid']), /movement/);
  assert.deepEqual(readdirSync(out), []);
});
