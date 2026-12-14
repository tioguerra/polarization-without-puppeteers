// Experiment grid of the article and Online Resource 1, in the original order.
import {execFileSync} from 'node:child_process';
import {existsSync} from 'node:fs';
import {availableParallelism} from 'node:os';
import {join, relative, resolve} from 'node:path';
import {parseArgs} from 'node:util';
import {isMainThread, parentPort, Worker} from 'node:worker_threads';
import {filename, parseOptions, run} from '../model/simulate.mjs';

const RAW = join(import.meta.dirname, '../results/raw');

const main = Array.from({length: 100}, (_, i) => 40009 + 97 * i);
const small = Array.from({length: 20}, (_, i) => 801 + i);
const reaches = [1, 2, 3, 5, 7, 10, 20], replies = ['yes', 'no'];

export function* experiments(out = RAW) {
  function job(group, reach, reply, seed, ...extra) {
    const options = parseOptions(['--reach', String(reach), '--reply', reply, '--seed', String(seed),
      '--out', join(out, group), '--skip-existing', 'yes', ...extra]);
    return {group, options};
  }
  for (const s of main) for (const q of replies) {
    for (const r of reaches) {
      yield job('main', r, q, s);
      yield job('neutral', r, q, s, '--catalog', 'neutral');
      yield job('still', r, q, s, '--movement', 'no');
    }
    yield job('everyone', 1, q, s, '--listeners', 'all');
  }
  for (const s of small) for (const q of replies) {
    for (const r of [1, 20]) {
      for (const b of [5, 10, 20, 40]) yield job('gradual', r, q, s, '--beta', String(b));
      yield job('long', r, q, s, '--rounds', '10000', '--snapshots', '0,100,500,1000,3000,5000,7500,10000');
    }
    for (const r of reaches) for (const l of [10, 40]) yield job('listeners', r, q, s, '--listeners', String(l));
  }
  for (const s of main) for (const q of replies) {
    yield job('early', 20, q, s, '--rounds', '251', '--snapshots', '0,250', '--detail', '50,100');
  }
  // measure.example reads listeners at t=384 and t=421. The original
  // --detail 0 stops at 399. Recording the next round changes no draws.
  yield job('narrative', 20, 'yes', 40203, '--detail', '0,1', '--person', '218', '--first', '200');
  yield job('narrative', 20, 'no', 40203, '--person', '218');
}

function defaultJobs() {
  if (process.platform === 'darwin' && process.arch === 'arm64') {
    try {
      const cores = Number(execFileSync('sysctl', ['-n', 'hw.perflevel0.physicalcpu'], {stdio: ['ignore', 'pipe', 'ignore']}));
      if (cores > 0) return Math.min(cores, availableParallelism());
    } catch { /* No performance/efficiency split reported. */ }
  }
  return Math.max(1, availableParallelism() - 1);
}

// Send a new job only when a worker finishes. No model state crosses jobs;
// the normalized catalog and the angle tables stay hot in each worker.
async function pool(tasks, jobs, out) {
  const workers = [], start = performance.now(), counts = {ran: 0, extended: 0, skipped: 0};
  let next = 0, done = 0;
  try {
    for (let i = 0; i < jobs; i++) workers.push(new Worker(new URL(import.meta.url)));
    await Promise.all(workers.map(worker => new Promise((resolve, reject) => {
      const send = () => worker.postMessage(next < tasks.length ? tasks[next++] : null);
      worker.once('error', reject);
      worker.once('exit', code => code === 0 ? resolve() : reject(new Error(`Worker exited with code ${code}`)));
      worker.on('message', ({file, status, seconds}) => {
        counts[status]++;
        done++;
        if (status !== 'skipped' || done % 100 === 0) console.log(`[${done}/${tasks.length}] ${status} ${relative(out, file)} ${seconds.toFixed(2)} s`);
        send();
      });
      send();
    })));
  } finally {
    await Promise.all(workers.map(w => w.terminate()));
  }
  if (done !== tasks.length) throw new Error(`Incomplete batch: ${done}/${tasks.length}`);
  console.log(JSON.stringify({...counts, seconds: (performance.now() - start) / 1000}));
}

async function cli() {
  const {values: args} = parseArgs({options: {
    'dry-run': {type: 'boolean'}, out: {type: 'string'},
    jobs: {type: 'string'}, group: {type: 'string'}, seed: {type: 'string'}, reach: {type: 'string'},
  }});
  const pilot = ['n1', 'n1-reference', 'n3', 'fine', 'n4', 'n6'].includes(args.group);
  if (args.out === '') throw new Error('Invalid --out');
  const out = resolve(args.out ?? RAW);
  if (pilot && (!args.out || out === RAW)) throw new Error(`${args.group} requires --out separate from the reference raw directory`);
  const requested = Number(args.jobs ?? process.env.JOBS ?? defaultJobs());
  if (!Number.isInteger(requested) || requested < 1 || requested > availableParallelism()) {
    throw new Error(`--jobs must be between 1 and ${availableParallelism()}`);
  }
  const tasks = [...(pilot ? revisionGrid(out, args.group) : experiments(out))].filter(({group, options: o}) =>
    (args.group === undefined || args.group === group) &&
    (args.seed === undefined || args.seed === String(o.seed)) &&
    (args.reach === undefined || args.reach === (o.listeners === 'all' ? 'all' : String(o.reach))));
  if (!tasks.length) throw new Error('No runs match the filters');
  const jobs = Math.min(requested, tasks.length);
  const groups = {}, byFilename = {present: 0, pending: 0};
  for (const {options, group} of tasks) {
    groups[group] = (groups[group] ?? 0) + 1;
    // The preview only counts names. Each worker rechecks contents before
    // skipping an existing file, including when resuming a previous batch.
    if (existsSync(filename(options))) byFilename.present++;
    else byFilename.pending++;
  }
  console.log(JSON.stringify({total: tasks.length, groups, jobs, out, byFilename}));
  if (!args['dry-run']) await pool(tasks, jobs, out);
}

// Opt in to revision conditions; the published grid and filenames are unchanged.
function* revisionGrid(out, group) {
  const reach = group === 'n4' ? '3' : '20';
  const probabilities = group === 'fine' ? ['0.30','0.35','0.40','0.45'] : ['0.05','0.10','0.25','0.50','0.75'];
  const rules = ['n3', 'fine'].includes(group) ? probabilities.map(p => ['--reply-probability', p])
    : group === 'n1' ? [['--reply-mode', 'uniform']] : replies.map(reply => ['--reply', reply]);
  const extra = group === 'n6' ? ['--renew', '0.001'] : group === 'n4' ? ['--global-slots', '5'] : [];
  for (const seed of main) for (const rule of rules) {
    const options = parseOptions(['--reach', reach, '--seed', String(seed), '--diagnostics', 'yes', '--detail', '50,100',
      '--out', join(out, group), '--skip-existing', 'yes', ...rule, ...extra]);
    yield {group, options};
  }
}

if (!isMainThread) {
  parentPort.on('message', job => {
    if (!job) parentPort.close();
    else parentPort.postMessage(run(job.options));
  });
} else if (process.argv[1] === import.meta.filename) {
  await cli();
}
