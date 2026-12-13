import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {join} from 'node:path';
import {test} from 'node:test';
import {paired} from './benchmark.mjs';

const here = import.meta.dirname;
const compare = args => paired(args).data;

test('seeded initial state and output format', () => {
  const data = compare(['--seed', '40203', '--reach', '20', '--rounds', '0']);
  assert.equal(data.snapshots[0].length, 400);
});

test('ordered listeners, movement, acceptance and forgetting without replies', () => {
  const data = compare(['--seed', '801', '--reach', '3', '--listeners', '10', '--reply', 'no',
    '--rounds', '26', '--snapshots', '0,1,10,26']);
  assert.ok(data.stats.learned > 0 && data.stats.rejected > 0);
});

test('example community: counterpoints, parent links, listener log and person 218', () => {
  const data = compare(['--seed', '40203', '--reach', '20', '--rounds', '12',
    '--snapshots', '0,2,12', '--first', '4', '--detail', '0,1,10', '--person', '218']);
  assert.ok(data.stats.replies > 0 && data.trail.length > 0);
  assert.equal(data.first[421 * 3 + 2], 384);
});

test('static neighbors, neutral catalog and a shuffled audience of up to 40', () => {
  compare(['--movement', 'no', '--catalog', 'neutral', '--seed', '40009', '--reach', '2',
    '--listeners', '40', '--rounds', '18', '--snapshots', '0,5,18', '--detail', '5']);
});

test('everyone hears in ID order, excluding the speaker', () => {
  const data = compare(['--listeners', 'all', '--seed', '40009', '--rounds', '3',
    '--snapshots', '0,1,3', '--person', '18', '--first', '3']);
  assert.equal(data.stats.hearings, data.stats.messages * 399);
});

test('gradual acceptance uses the same stream, including recorded reactions', () => {
  compare(['--seed', '812', '--reach', '20', '--beta', '10', '--rounds', '35',
    '--snapshots', '0,20,35', '--detail', '31', '--person', '15']);
});

test('cascade roots and replies across round 1000', () => {
  const data = compare(['--seed', '40009', '--reach', '1', '--movement', 'no', '--listeners', '2',
    '--rounds', '1002', '--snapshots', '1000,1002']);
  assert.ok(data.cascade.replies > 0);
  assert.equal(data.cascade.utterances, 800);
});

test('benchmark runs both CLIs from scratch and reports actual paired timings', () => {
  const text = execFileSync(process.execPath, [join(here, 'benchmark.mjs'), '--seed', '801',
    '--rounds', '1', '--reply', 'no', '--repeat', '2'], {encoding: 'utf8'});
  const report = JSON.parse(text);
  assert.equal(report.file, 'R1_noreply_s801.json.gz');
  assert.equal(report.jsonIdentical, true);
  assert.equal(report.pairs.length, 2);
  assert.ok(report.pairs.every(p => p.original > 0 && p.optimized > 0));
  assert.equal(report.speedup, report.original / report.optimized);
});
