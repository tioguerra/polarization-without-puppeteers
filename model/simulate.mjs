// One simulation. See experiments/run_all.sh for the runs of the article.
//
// node model/simulate.mjs --reach 20 --seed 40009 --out results/raw/main
//   [--listeners 20|all] [--reply yes|no] [--movement yes|no] [--catalog usual|neutral] [--beta 5]
//   [--rounds 3000] [--snapshots 0,100,3000]
//   [--detail 0,1]   keep every listener of every utterance in these rounds
//   [--person 218]   keep everything this person hears
//   [--skip-existing yes]  do nothing if the output file is already there
//   [--first 200]    keep speaker, statement and parent utterance of every utterance in the first rounds
import {readFileSync, writeFileSync, mkdirSync, existsSync, renameSync} from 'node:fs';
import {gzipSync} from 'node:zlib';
import {join, dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {Model, PARAMETERS} from './model.mjs';

const DATA = join(dirname(fileURLToPath(import.meta.url)), '../catalog/data');
const options = {reach: '1', listeners: '20', reply: 'yes', movement: 'yes', catalog: 'usual', beta: '', seed: '1', rounds: '3000',
  snapshots: '0,10,25,50,100,250,500,1000,1500,2000,2500,3000', out: 'results/raw/other', detail: '', person: '-1', first: '0', 'skip-existing': 'no'};
for (let i = 2; i < process.argv.length; i += 2) {
  const name = process.argv[i].replace(/^--/, '');
  if (!(name in options)) throw new Error(`Unknown option: ${name}`);
  options[name] = process.argv[i + 1];
}
const reach = Number(options.reach), seed = Number(options.seed), rounds = Number(options.rounds), person = Number(options.person);
const listeners = options.listeners === 'all' ? 'all' : Number(options.listeners), beta = options.beta === '' ? null : Number(options.beta);
const snapshots = new Set(options.snapshots.split(',').map(Number)), detail = new Set(options.detail === '' ? [] : options.detail.split(',').map(Number));

// Catalog: centre the scores on their mean (usual catalog only) and scale each statement to unit length.
const statements = JSON.parse(readFileSync(join(DATA, 'statements.json'), 'utf8')), N = statements.length;
const raw = readFileSync(join(DATA, options.catalog === 'neutral' ? 'neutral.f64' : 'scores.f64'));
const scores = new Float64Array(raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.length)), K = scores.length / N;
const X = new Float64Array(N * K), mean = new Float64Array(K);
if (options.catalog === 'usual') for (let i = 0; i < N; i++) for (let k = 0; k < K; k++) mean[k] += scores[i * K + k] / N;
for (let i = 0; i < N; i++) {
  let norm = 0;
  for (let k = 0; k < K; k++) { const v = scores[i * K + k] - mean[k]; X[i * K + k] = v; norm += v * v; }
  for (let k = 0; k < K; k++) X[i * K + k] /= Math.sqrt(norm);
}

const name = [listeners === 'all' ? 'all' : `R${reach}`, options.reply === 'yes' ? 'reply' : 'noreply',
  listeners !== 'all' && listeners !== 20 ? `L${listeners}` : '', options.movement === 'yes' ? '' : 'still', beta === null ? '' : `beta${beta}`,
  `s${seed}`].filter(Boolean).join('_');
const file = join(options.out, `${name}.json.gz`);
if (options['skip-existing'] === 'yes' && existsSync(file)) process.exit(0);
const start = Date.now();
const model = new Model({vectors: X, k: K, issues: statements.map(s => s.issue)},
  {reach, listeners, reply: options.reply === 'yes', movement: options.movement === 'yes', beta, seed});

const perRound = PARAMETERS.people, total = rounds * perRound;
const output = {listeners: options.listeners, reach: listeners === 'all' ? null : reach, reply: options.reply, movement: options.movement,
  catalog: options.catalog, beta, seed, rounds, snapshots: {}};

// Cascades: an utterance is a child of the last utterance that its speaker rejected, if it replies to it.
const parent = new Int32Array(total).fill(-1), root = new Int32Array(total);
const heard = new Array(Math.ceil(rounds / 100) * 2).fill(0);   // hearings and rejections in each block of 100 rounds
const details = [], trail = [], first = [];
let opposed = 0;
for (let r = 0; r <= rounds; r++) {
  if (snapshots.has(r)) output.snapshots[r] = model.people.map(q => ({x: +q.x.toFixed(4), y: +q.y.toFixed(4), m: [...q.memory]}));
  if (r === rounds) break;
  for (let u = 0; u < perRound; u++) {
    const t = r * perRound + u, utterance = model.utter((listener, statement, react) => {
      const watched = log !== null || listener.id === person, cosine = watched ? model.cosine(listener, statement) : 0, knew = listener.knows[statement];
      const accepted = react();
      if (!accepted) listener.source = t;
      const block = Math.floor(r / 100) * 2;
      heard[block]++; if (!accepted) heard[block + 1]++;
      const outcome = accepted ? (knew ? 2 : 1) : 0;   // 0 rejected, 1 accepted and new, 2 accepted and already known
      if (log !== null) log.push([listener.id, +cosine.toFixed(4), outcome]);
      if (listener.id === person) trail.push([t, statement, +cosine.toFixed(4), outcome]);
    });
    const source = utterance.speaker.source ?? -1;
    utterance.speaker.source = -1;
    if (utterance.replyTo !== null && source >= 0) { parent[t] = source; root[t] = root[source]; } else root[t] = t;
    if (utterance.replyTo !== null && model.similarity[utterance.statement * N + utterance.replyTo] < 0) opposed++;
    if (r < Number(options.first)) first.push(utterance.speaker.id, utterance.statement, parent[t]);
    const log = detail.has(r) ? [] : null;
    utterance.deliver();
    if (log !== null) details.push({utterance: t, speaker: utterance.speaker.id, statement: utterance.statement, parent: parent[t], listeners: log});
  }
}

// Cascade sizes of the utterances from round 1,000 on.
if (rounds > 1000) {
  const size = new Int32Array(total);
  for (let t = 0; t < total; t++) size[root[t]]++;
  const sizes = {}; let replies = 0;
  for (let t = 1000 * perRound; t < total; t++) if (parent[t] < 0) sizes[size[t]] = (sizes[size[t]] ?? 0) + 1; else replies++;
  output.cascade = {utterances: total - 1000 * perRound, replies, sizes};
}
output.stats = model.stats;
output.opposedReplies = model.stats.replies ? opposed / model.stats.replies : null;
output.heard = heard;
if (details.length) output.details = details;
if (person >= 0) output.trail = trail;
if (first.length) output.first = first;

mkdirSync(options.out, {recursive: true});
writeFileSync(file + '.tmp', gzipSync(JSON.stringify(output)));
renameSync(file + '.tmp', file);
console.log(`ok ${options.out}/${name} ${((Date.now() - start) / 1000).toFixed(0)} s`);
