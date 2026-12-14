import test from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {tmpdir} from 'node:os';
const preview = (...args) => JSON.parse(execFileSync(process.execPath, ['experiments/run_all.mjs','--group','fine','--out',tmpdir(),'--dry-run',...args]));
test('opt-in refinement: four probabilities per original seed', () => {
  assert.equal(preview().total, 400);
  assert.equal(preview('--seed','40009','--reach','20').total, 4);
});
