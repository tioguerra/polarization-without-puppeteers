// Compare fresh CLI processes, including startup, catalog, snapshots, gzip and
// writing to disk. Validation and cleanup are outside both timed intervals.
import {execFileSync} from 'node:child_process';
import {mkdtempSync, readdirSync, readFileSync, rmSync} from 'node:fs';
import {cpus, tmpdir} from 'node:os';
import {join} from 'node:path';
import {gunzipSync} from 'node:zlib';

export const revision = '6f8bf2fb5e184fd9390d042b4a23c5c176abea0f';
const repo = join(import.meta.dirname, '..');

// Extract only the reference model and its catalog. No second simulator is
// installed or kept on the current branch. Both runs use the same Node binary.
function originalRunner(root) {
  const archive = execFileSync('git', ['archive', '--format=tar', revision, 'model',
    'catalog/data/statements.json', 'catalog/data/scores.f64', 'catalog/data/neutral.f64'],
    {cwd: repo, maxBuffer: 16 * 1024 * 1024});
  execFileSync('tar', ['-xf', '-', '-C', root], {input: archive});
  return join(root, 'model/simulate.mjs');
}

export function paired(args, reverse = false) {
  if (args.includes('--out') || args.includes('--skip-existing')) throw new Error('The benchmark manages its own output');
  if (args.length % 2) throw new Error('Supply options as --name value pairs');
  const root = mkdtempSync(join(tmpdir(), 'pwp-compare-'));
  try {
    const scripts = {original: originalRunner(root), optimized: join(repo, 'model/simulate.mjs')};
    const times = {}, files = {}, buffers = {};
    for (const key of reverse ? ['optimized', 'original'] : ['original', 'optimized']) {
      const dir = join(root, key), start = performance.now();
      execFileSync(process.execPath, [scripts[key], ...args, '--out', dir], {stdio: 'pipe'});
      times[key] = (performance.now() - start) / 1000;
      const names = readdirSync(dir);
      if (names.length !== 1) throw new Error(`Unexpected outputs: ${names}`);
      files[key] = names[0];
      buffers[key] = readFileSync(join(dir, names[0]));
    }
    if (files.original !== files.optimized) throw new Error(`File mismatch: ${JSON.stringify(files)}`);
    const ref = gunzipSync(buffers.original), fast = gunzipSync(buffers.optimized);
    if (!ref.equals(fast)) {
      let i = 0;
      while (i < ref.length && ref[i] === fast[i]) i++;
      throw new Error(`JSON divergence at ${i}: expected ${ref.toString('utf8', i, i + 90)}, got ${fast.toString('utf8', i, i + 90)}`);
    }
    return {file: files.original, times, gzipIdentical: buffers.original.equals(buffers.optimized), data: JSON.parse(fast)};
  } finally {
    rmSync(root, {recursive: true, force: true});
  }
}

function median(xs) {
  xs.sort((a, b) => a - b);
  const mid = Math.floor(xs.length / 2);
  return xs.length % 2 ? xs[mid] : (xs[mid - 1] + xs[mid]) / 2;
}

if (process.argv[1] === import.meta.filename) {
  const args = process.argv.slice(2), index = args.indexOf('--repeat');
  const repeat = index < 0 ? 1 : Number(args.splice(index, 2)[1]);
  if (!Number.isSafeInteger(repeat) || repeat < 1) throw new Error('Invalid --repeat');
  const pairs = [];
  let gzipIdentical = true, file, rounds;
  for (let i = 0; i < repeat; i++) {
    const result = paired(args, i % 2 === 1);
    pairs.push(result.times);
    gzipIdentical &&= result.gzipIdentical;
    file = result.file;
    rounds = result.data.rounds;
  }
  const original = median(pairs.map(p => p.original)), optimized = median(pairs.map(p => p.optimized));
  console.log(JSON.stringify({revision, cpu: cpus()[0].model, node: process.version, args, file, rounds, pairs,
    original, optimized, speedup: original / optimized, jsonIdentical: true, gzipIdentical}));
}
