// One simulation. See experiments/run_all.sh for the runs of the article.
//
// node model/simulate.mjs --reach 20 --seed 40009 --out results/raw/main
//   [--listeners 20|all] [--reply yes|no] [--movement yes|no] [--catalog usual|neutral] [--beta 5]
//   [--rounds 3000] [--snapshots 0,100,3000]
//   [--detail 0,1]   keep every listener of every utterance in these rounds
//   [--person 218]   keep everything this person hears
//   [--skip-existing yes]  reuse a compatible completed run
//   [--first 200]    keep speaker, statement and parent utterance of every utterance in the first rounds
//   [--reply-mode weighted|uniform] [--reply-probability 0..1] [--diagnostics yes|no]
//   [--global-slots 5]  reserve this many audience slots for global draws (and fill any local shortfall)
import {createHash} from 'node:crypto';
import {existsSync, mkdirSync, readFileSync, renameSync, rmSync, writeFileSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {threadId} from 'node:worker_threads';
import {gunzipSync, gzipSync} from 'node:zlib';
import {Model, PARAMETERS, Random} from './model.mjs';

const DATA = join(import.meta.dirname, '../catalog/data');
const catalogs = new Map();
const perRound = PARAMETERS.people, cascadeStart = 1000 * perRound;
const defaults = {
  reach: '1', listeners: '20', reply: 'yes', movement: 'yes', catalog: 'usual', beta: '', seed: '1', rounds: '3000',
  snapshots: '0,10,25,50,100,250,500,1000,1500,2000,2500,3000', out: 'results/raw/other',
  detail: '', person: '-1', first: '0', 'skip-existing': 'no', 'reply-mode': 'weighted', diagnostics: 'no',
  'reply-probability': '', 'global-slots': '0', renew: '0',
};

function catalog(name) {
  if (catalogs.has(name)) return catalogs.get(name);
  const issues = JSON.parse(readFileSync(join(DATA, 'statements.json'), 'utf8')).map(s => s.issue);
  const raw = readFileSync(join(DATA, name === 'neutral' ? 'neutral.f64' : 'scores.f64'));
  const vectors = new Float64Array(raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.length));
  const n = issues.length, k = vectors.length / n, mean = new Float64Array(k);
  if (n > 65535 || n < PARAMETERS.memory || !Number.isInteger(k)) throw new Error('Invalid catalog size');
  // Preserve the reference order, including division *before* accumulation.
  if (name === 'usual') {
    for (let i = 0; i < n; i++) for (let d = 0; d < k; d++) mean[d] += vectors[i * k + d] / n;
  }
  for (let i = 0; i < n; i++) {
    let norm = 0;
    for (let d = 0; d < k; d++) {
      const v = vectors[i * k + d] -= mean[d];
      norm += v * v;
    }
    if (!(norm > 0 && Number.isFinite(norm))) throw new Error(`Invalid statement ${i}`);
    const length = Math.sqrt(norm);
    for (let d = 0; d < k; d++) vectors[i * k + d] /= length;
  }
  const result = {k, vectors, issues};
  catalogs.set(name, result);
  return result;
}

export function parseOptions(args) {
  const o = {...defaults};
  for (let i = 0; i < args.length; i += 2) {
    const key = args[i].slice(2);
    if (!args[i].startsWith('--') || !Object.hasOwn(o, key) || i + 1 >= args.length) throw new Error(`Invalid option: ${args[i]}`);
    o[key] = args[i + 1];
  }
  for (const key of ['reply', 'movement', 'skip-existing', 'diagnostics']) {
    if (!['yes', 'no'].includes(o[key])) throw new Error(`--${key} must be yes or no`);
  }
  if (!['usual', 'neutral'].includes(o.catalog)) throw new Error('--catalog must be usual or neutral');
  if (!['weighted', 'uniform'].includes(o['reply-mode'])) throw new Error('Invalid --reply-mode');
  if (o['reply-mode'] !== 'weighted' && o.reply !== 'yes') throw new Error('--reply-mode uniform requires --reply yes');
  const probability = o['reply-probability'];
  o['reply-probability'] = probability === '' ? null : Number(probability);
  if (probability !== '' && (!probability.trim() || !Number.isFinite(o['reply-probability']) ||
      o['reply-probability'] < 0 || o['reply-probability'] > 1 || o.reply !== 'yes' || o['reply-mode'] !== 'weighted')) {
    throw new Error('--reply-probability requires a value in [0,1], weighted mode and --reply yes');
  }
  if (o.listeners !== 'all' && !/^\d+$/.test(o.listeners)) throw new Error('Invalid --listeners');
  if (!/^\d+$/.test(o['global-slots'])) throw new Error('Invalid --global-slots');
  o['global-slots'] = Number(o['global-slots']);
  if (o['global-slots'] && (o.listeners === 'all' || o['global-slots'] > Number(o.listeners) ||
      Number(o.listeners) >= PARAMETERS.people)) throw new Error('--global-slots requires a finite listener cap below population size');
  for (const key of ['seed', 'rounds', 'first', 'person']) {
    if (!o[key].trim() || !Number.isSafeInteger(Number(o[key]))) throw new Error(`Invalid --${key}`);
    o[key] = Number(o[key]);
  }
  if (o.rounds < 0 || o.rounds * PARAMETERS.people > 0x7fffffff) throw new Error('Invalid --rounds');
  if (o.first < 0) throw new Error('Invalid --first');
  if (o.person < -1 || o.person >= PARAMETERS.people) throw new Error('Invalid --person');
  o.reach = Number(o.reach);
  o.beta = o.beta === '' ? null : Number(o.beta);
  if (!Number.isFinite(o.reach) || o.reach < 0) throw new Error('Invalid --reach');
  if (o.beta !== null && !Number.isFinite(o.beta)) throw new Error('Invalid --beta');
  for (const key of ['snapshots', 'detail']) {
    const values = o[key] === '' && key === 'detail' ? [] : o[key].split(',');
    if (values.some(v => !/^\d+$/.test(v))) throw new Error(`Invalid --${key}`);
    o[key] = new Set(values.map(Number));
  }
  if (!['0','0.001'].includes(o.renew) || (o.renew !== '0' && o.beta !== null)) throw new Error('Invalid --renew');
  o.renew = Number(o.renew);
  if (!o.out) throw new Error('Invalid --out');
  o.out = resolve(o.out);
  return o;
}

export function filename(o) {
  const name = [o.listeners === 'all' ? 'all' : `R${o.reach}`, o.reply === 'yes' ? 'reply' : 'noreply',
    o.listeners !== 'all' && Number(o.listeners) !== 20 ? `L${Number(o.listeners)}` : '',
    o.movement === 'yes' ? '' : 'still', o.beta === null ? '' : `beta${o.beta}`, `s${o.seed}`];
  const config = configuration(o);
  if (config) name.push(config.replyMode, createHash('sha256').update(JSON.stringify(config)).digest('hex').slice(0, 20));
  return join(o.out, `${name.filter(Boolean).join('_')}.json.gz`);
}

function metadata(o) {
  const {listeners, reply, movement, catalog, beta, seed, rounds} = o;
  return {listeners, reach: listeners === 'all' ? null : o.reach, reply, movement, catalog, beta, seed, rounds};
}

function configuration(o) {
  if (o['reply-mode'] === 'weighted' && o.diagnostics === 'no' && o['reply-probability'] === null && !o['global-slots'] && !o.renew) return null;
  const sorted = s => [...s].sort((a, b) => a - b);
  return {schema: 1, ...(o.renew ? {renew: o.renew} : {}), ...metadata(o), replyMode: o['reply-mode'], diagnostics: o.diagnostics === 'yes',
    snapshots: sorted(o.snapshots), detail: sorted(o.detail), person: o.person, first: o.first,
    ...(o['reply-probability'] === null ? {} : {replyProbability: o['reply-probability']}),
    ...(o['global-slots'] ? {globalSlots: o['global-slots']} : {})};
}

function simulate(o) {
  const model = new Model(catalog(o.catalog), {
    seed: o.seed, reach: o.reach, beta: o.beta, reply: o.reply === 'yes', movement: o.movement === 'yes',
    listeners: o.listeners === 'all' ? 'all' : Number(o.listeners), replyMode: o['reply-mode'],
    replyProbability: o['reply-probability'] ?? 1, globalSlots: o['global-slots'],
  });
  const output = {...metadata(o), snapshots: {}};
  const config = configuration(o);
  if (config) output.configuration = config;
  const external = o.renew ? new Random(o.seed ^ 0xd2511f53) : null;
  if (external) output.offers = [];
  const diagnostics = [];
  const audienceWindows = [];
  let mix = null;
  const heard = new Array(Math.ceil(o.rounds / 100) * 2).fill(0);
  const sizes = new Uint32Array(Math.max(0, o.rounds * perRound - cascadeStart));
  const details = [], first = [], trail = [];
  let lateReplies = 0;
  for (let r = 0; r <= o.rounds; r++) {
    if (o.snapshots.has(r)) output.snapshots[r] = model.snapshot();
    if (r === o.rounds) break;
    const block = Math.floor(r / 100) * 2, detailed = o.detail.has(r);
    if (o.diagnostics === 'yes' && r % 100 === 0) {
      model.window = {start: r, end: Math.min(r + 100, o.rounds), pending: 0, eligible: 0, noAlternative: 0,
        declined: 0, replies: 0, opposed: 0, ties: 0};
      diagnostics.push(model.window);
    }
    if (o['global-slots'] && r % 100 === 0) {
      mix = {start: r, end: Math.min(r + 100, o.rounds), turns: Math.min(100, o.rounds - r) * perRound,
        localSlots: 0, globalSlots: 0, localShortfall: 0, turnsShort: 0, globalNear: 0, globalFar: 0,
        localRejected: 0, globalNearRejected: 0, globalFarRejected: 0, distanceSumRadii: 0};
      audienceWindows.push(mix);
    }
    for (let u = 0; u < perRound; u++) {
      const t = r * perRound + u;
      const {speaker, statement, replyTo} = model.utter();
      const parent = replyTo === null ? -1 : speaker.source;
      speaker.source = -1;
      // Only roots from round 1,000 on contribute sizes. Later replies to older
      // cascades count as replies but do not create new roots.
      const root = parent < 0 ? t : speaker.root;
      if (root >= cascadeStart) sizes[root - cascadeStart]++;
      if (t >= cascadeStart && parent >= 0) lateReplies++;
      if (r < o.first) first.push(speaker.id, statement, parent);
      const log = detailed ? [] : null;
      const count = model.drawAudience(speaker.id);
      if (mix) {
        const local = model.localDrawn, short = count - o['global-slots'] - local;
        mix.localSlots += local;
        mix.globalSlots += count - local;
        mix.localShortfall += short;
        mix.turnsShort += Number(short > 0);
      }
      heard[block] += count;
      for (let i = 0; i < count; i++) {
        const p = model.people[model.ids[i]], watched = detailed || p.id === o.person;
        const c = watched ? model.cosine(p, statement) : 0, knew = p.knows[statement];
        let far = false;
        if (mix) {
          const distance = Math.hypot(p.x - speaker.x, p.y - speaker.y);
          mix.distanceSumRadii += distance / PARAMETERS.radius;
          if (i >= model.localDrawn) {
            far = distance > model.limit;
            if (far) mix.globalFar++;
            else mix.globalNear++;
          }
        }
        const ok = model.listen(p, statement, speaker);
        if (!ok) {
          if (mix) {
            if (i < model.localDrawn) mix.localRejected++;
            else if (far) mix.globalFarRejected++;
            else mix.globalNearRejected++;
          }
          p.source = t; p.root = root;
          heard[block + 1]++;
        }
        if (watched) {
          const outcome = ok ? (knew ? 2 : 1) : 0, cosine = +c.toFixed(4);
          if (log) log.push([p.id, cosine, outcome]);
          if (p.id === o.person) trail.push([t, statement, cosine, outcome]);
        }
      }
      // All four draws are unconditional given a hit, even for a known or rejected statement.
      if (external && external.next() < o.renew) {
        const statementId = Math.floor(external.next() * model.n);
        const agent = Math.floor(external.next() * perRound);
        const outcome = model.offer(model.people[agent], statementId, external.next(), external.next());
        output.offers.push([t, agent, statementId, outcome]);
      }
      if (log) details.push({utterance: t, speaker: speaker.id, statement, parent, listeners: log});
    }
  }
  if (sizes.length) {
    const histogram = {};
    for (const n of sizes) if (n) histogram[n] = (histogram[n] ?? 0) + 1;
    output.cascade = {utterances: sizes.length, replies: lateReplies, sizes: histogram};
  }
  output.stats = model.stats;
  output.opposedReplies = model.stats.replies ? model.opposed / model.stats.replies : null;
  output.heard = heard;
  if (o.diagnostics === 'yes') output.diagnostics = diagnostics.map((w, i) => ({...w,
    turns: (w.end - w.start) * perRound, hearings: heard[2 * i], rejections: heard[2 * i + 1]}));
  if (o['global-slots']) output.audienceWindows = audienceWindows;
  if (details.length) output.details = details;
  if (o.person >= 0) output.trail = trail;
  if (first.length) output.first = first;
  return output;
}

// A filename alone cannot distinguish the two catalogs, round counts or logs.
// Read the gzip to its end (CRC) before treating it as a completed simulation.
function checkExisting(file, o) {
  const raw = readFileSync(file);
  let d;
  try { d = JSON.parse(gunzipSync(raw)); }
  catch (cause) { throw new Error(`Invalid gzip/JSON: ${file}`, {cause}); }
  const people = PARAMETERS.people, snaps = [...o.snapshots].filter(r => r <= o.rounds);
  const logged = [...o.detail].filter(r => r < o.rounds);
  const config = configuration(o);
  // The former narrative logged only utterances 0..399. The example also
  // uses 421. Accept this one upgrade only if all preexisting data agree.
  const legacy = !config && o.seed === 40203 && o.reach === 20 && o.reply === 'yes' && o.person === 218 &&
    o.first === 200 && logged.length === 2 && o.detail.has(0) && o.detail.has(1) &&
    d.details?.length === people && d.details.every((entry, i) => entry.utterance === i);
  if (Object.entries(metadata(o)).some(([key, v]) => d[key] !== v) ||
      JSON.stringify(d.configuration ?? null) !== JSON.stringify(config) ||
      (config?.renew && !Array.isArray(d.offers)) ||
      (config?.diagnostics && d.diagnostics?.length !== Math.ceil(o.rounds / 100)) ||
      (config?.globalSlots && d.audienceWindows?.length !== Math.ceil(o.rounds / 100)) ||
      d.stats?.messages !== o.rounds * people || d.heard?.length !== Math.ceil(o.rounds / 100) * 2 ||
      Object.keys(d.snapshots ?? {}).length !== snaps.length || snaps.some(r => d.snapshots[r]?.length !== people) ||
      (!legacy && (d.details?.length ?? 0) !== logged.length * people) ||
      d.details?.some(e => !o.detail.has(Math.floor(e.utterance / people))) ||
      (d.first?.length ?? 0) !== Math.min(o.first, o.rounds) * people * 3 ||
      Array.isArray(d.trail) !== (o.person >= 0) || Boolean(d.cascade) !== (o.rounds > 1000)) {
    throw new Error(`Incompatible run: ${file}. Choose a different --out.`);
  }
  return legacy ? d : null;
}

export function run(o) {
  const file = filename(o), tmp = `${file}.${process.pid}.${threadId}.tmp`;
  const start = performance.now();
  let legacy = null;
  if (o['skip-existing'] === 'yes' && existsSync(file)) {
    legacy = checkExisting(file, o);
    if (!legacy) return {file, status: 'skipped', seconds: (performance.now() - start) / 1000};
  }
  const result = simulate(o);
  if (legacy) {
    const previous = {...result, details: result.details.slice(0, perRound)};
    if (JSON.stringify(previous) !== JSON.stringify(legacy)) throw new Error(`Cannot safely extend ${file}`);
  }
  mkdirSync(o.out, {recursive: true});
  try {
    writeFileSync(tmp, gzipSync(JSON.stringify(result)));
    renameSync(tmp, file);
  } catch (error) {
    rmSync(tmp, {force: true});
    throw error;
  }
  return {file, status: legacy ? 'extended' : 'ran', seconds: (performance.now() - start) / 1000};
}

if (process.argv[1] === import.meta.filename) {
  const {file, status, seconds} = run(parseOptions(process.argv.slice(2)));
  if (status !== 'skipped') console.log(`ok ${file} ${seconds.toFixed(2)} s`);
}
