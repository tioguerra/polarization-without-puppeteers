// Agent-based model of Section 3 of the article.
//
// A statement is a unit vector of scores. A person remembers `memory` statements, and their values are the mean of
// these vectors. In each utterance one person speaks: they move by a small random step, voice a statement, and
// `listeners` people drawn within `reach` conversation radii accept or reject it.

export const PARAMETERS = Object.freeze({
  people: 400,
  memory: 120,
  side: 2,            // side of the square social space
  radius: .128,       // conversation radius, the unit of reach
  minDistance: .04,
  step: .008,         // step toward (accept) or away from (reject) the speaker
  stepAngleSd: 2.5,   // degrees
  randomStep: .012,   // standard deviation of the speaker's random step, per axis
});

const EPSILON = 1e-12;
const P = PARAMETERS;
const replyTables = new WeakMap();

// Only statements on the same issue can be counterpoints. Store one square
// block per issue without assuming that the catalog is sorted or balanced.
function replyTable({n, k, vectors, issues}) {
  const groups = [...Map.groupBy(issues.keys(), i => issues[i]).values()];
  const cells = groups.reduce((s, g) => s + g.length ** 2, 0);
  const topic = new Uint16Array(n), row = new Uint32Array(n), col = new Uint16Array(n);
  const angle2 = new Float64Array(cells), opposed = new Uint8Array(cells);
  let offset = 0;
  for (const [id, group] of groups.entries()) {
    for (const [a, i] of group.entries()) {
      topic[i] = id; row[i] = offset; col[i] = a;
      for (let b = 0; b < a; b++) {
        const j = group[b];
        let dot = 0;
        for (let d = 0; d < k; d++) dot += vectors[i * k + d] * vectors[j * k + d];
        const s = Math.fround(dot);  // the reference rounds before taking acos
        angle2[offset + b] = angle2[row[j] + a] = (Math.PI - Math.acos(Math.max(-1, Math.min(1, s)))) ** 2;
        opposed[offset + b] = opposed[row[j] + a] = Number(s < 0);
      }
      offset += group.length;
    }
  }
  return {topic, row, col, angle2, opposed};
}

// Seeded mulberry32 streams, with Box-Muller normals.
export class Random {
  spare = null;
  constructor(seed) { this.state = seed >>> 0; }
  next() {
    let t = this.state = (this.state + 0x6D2B79F5) >>> 0;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  }
  normal() {
    if (this.spare !== null) { const value = this.spare; this.spare = null; return value; }
    const r = Math.sqrt(-2 * Math.log(Math.max(this.next(), Number.MIN_VALUE))), theta = 2 * Math.PI * this.next();
    this.spare = r * Math.sin(theta);
    return r * Math.cos(theta);
  }
}

const width = Math.ceil(P.side / P.minDistance) + 3;
const others = Array.from({length: P.people}, (_, speaker) =>
  Uint16Array.from({length: P.people - 1}, (_, i) => i < speaker ? i : i + 1));

function cell(x, y) {
  return (Math.floor(x / P.minDistance) + 1) * width + Math.floor(y / P.minDistance) + 1;
}

function reflect(value) {
  // Do not simplify (value + period) - period: its rounding affects future collisions.
  const period = 2 * P.side;
  const r = value >= 0 && value <= P.side ? (value + period) - period : ((value % period) + period) % period;
  return r > P.side ? period - r : r;
}

// Cells are small linked lists. Membership, not iteration order, determines
// collisions. Order DOES matter for drawing the audience.
class Space {
  x = new Float64Array(P.people);
  y = new Float64Array(P.people);
  head = new Int32Array(width * width).fill(-1);
  next = new Int32Array(P.people);

  free(id, x, y, c) {
    for (let row = c - width; row <= c + width; row += width) {
      for (let j = row - 1; j <= row + 1; j++) {
        for (let q = this.head[j]; q !== -1; q = this.next[q]) {
          if (q === id) continue;
          const dx = this.x[q] - x, dy = this.y[q] - y;
          if (dx * dx + dy * dy < P.minDistance ** 2) return false;
        }
      }
    }
    return true;
  }

  place(id, rng) {
    let x, y, c;
    do { x = rng.next() * P.side; y = rng.next() * P.side; c = cell(x, y); } while (!this.free(id, x, y, c));
    this.x[id] = x; this.y[id] = y;
    this.next[id] = this.head[c]; this.head[c] = id;
  }

  move(id, x, y) {
    const to = cell(x, y);
    if (!this.free(id, x, y, to)) return;
    const from = cell(this.x[id], this.y[id]);
    if (from !== to) {
      const head = this.head, next = this.next;
      let q = head[from];
      if (q === id) head[from] = next[id];
      else {
        while (next[q] !== id) q = next[q];
        next[q] = next[id];
      }
      next[id] = head[to]; head[to] = id;
    }
    this.x[id] = x; this.y[id] = y;
  }

  follow(id, speaker, accepts, steering) {
    const x = this.x[id], y = this.y[id], dx = this.x[speaker] - x, dy = this.y[speaker] - y;
    const distance = Math.hypot(dx, dy);
    if (distance <= EPSILON) return;
    const length = (accepts ? 1 : -1) * Math.min(P.step, distance);
    const angle = steering.normal() * P.stepAngleSd * Math.PI / 180, c = Math.cos(angle), s = Math.sin(angle);
    this.move(id, reflect(x + length * (c * dx - s * dy) / distance), reflect(y + length * (s * dx + c * dy) / distance));
  }

  neighbors(speaker, limit, ids) {
    const x = this.x, y = this.y, sx = x[speaker], sy = y[speaker], squared = limit * limit;
    // Reach 20 usually covers the whole square, but not near every corner.
    if (squared > P.side ** 2 / 2 &&
        Math.max(sx, P.side - sx) ** 2 + Math.max(sy, P.side - sy) ** 2 < squared - 1e-12) {
      ids.set(others[speaker]);
      return P.people - 1;
    }
    let count = 0;
    for (let i = 0; i < P.people; i++) {
      const dx = x[i] - sx, dy = y[i] - sy, diff = dx * dx + dy * dy - squared;
      // Use the exact original comparator in the rounding band at the boundary.
      if ((diff < -1e-12 || (diff <= 1e-12 && Math.hypot(dx, dy) <= limit)) && i !== speaker) ids[count++] = i;
    }
    return count;
  }
}

// Store positions together for neighborhood scans. The public accessors still
// provide current positions and exact values to step-by-step observers.
class Person {
  #model;
  constructor(model, id, memory, knows) {
    this.#model = model;
    this.id = id; this.memory = memory; this.knows = knows;
    this.heard = null; this.source = -1; this.root = -1;
    this.vector = new Float64Array(model.k); this.norm = 0; this.changes = 0;
  }
  get x() { return this.#model.space.x[this.id]; }
  get y() { return this.#model.space.y[this.id]; }
  get sum() { if (this.changes) this.#model.rebuild(this); return this.vector; }
  get length() { if (this.changes) this.#model.rebuild(this); return this.norm; }
}

export class Model {
  space = new Space();
  people = [];
  ids = new Uint16Array(P.people);
  candidates = new Uint16Array(P.memory);
  weights = new Float64Array(P.memory);
  opposed = 0;
  stats = {messages: 0, replies: 0, hearings: 0, accepted: 0, rejected: 0, learned: 0};

  /**
   * catalog: {vectors: Float64Array(n * k) of unit vectors, k, issues: issue of each statement}
   * options: reach (conversation radii), listeners (number, or 'all'), reply (counterpoints on or off),
   *          movement (on or off), beta (null for the sign rule, or the steepness of gradual acceptance), seed,
   *          replyMode (weighted or uniform), replyProbability (per eligible turn)
   */
  constructor(catalog, {reach, listeners = 20, reply = true, movement = true, beta = null, seed,
    replyMode = 'weighted', replyProbability = 1, globalSlots = 0}) {
    const p = PARAMETERS;
    this.X = catalog.vectors; this.k = catalog.k; this.issues = catalog.issues; this.n = this.issues.length;
    this.reach = listeners === 'all' ? 99 : reach;
    this.listeners = listeners; this.reply = reply && replyProbability !== 0; this.beta = beta;
    this.uniformReply = replyMode === 'uniform';
    this.replyProbability = replyProbability;
    // A gate draw must never advance the original choice or reception streams.
    this.replyGate = this.reply && replyProbability < 1 ? new Random(seed ^ 0x9e3779b9) : null;
    this.window = null;
    this.step = movement ? p.step : 0; this.randomStep = movement ? p.randomStep : 0;

    const n = this.n, k = this.k;
    if (n < P.memory || n > 65535 || !Number.isInteger(k) || k < 1 || this.X.length !== n * k) {
      throw new Error('Invalid catalog size');
    }
    this.data = {n, k, vectors: this.X, issues: this.issues};
    if (this.reply) {
      if (!replyTables.has(catalog)) replyTables.set(catalog, replyTable(this.data));
      this.replies = replyTables.get(catalog);
    }
    const world = new Random(seed ^ 0x243f6a88);
    this.schedule = new Random(seed ^ 0x13198a2e);
    this.motion = new Random(seed ^ 0x03707344);
    this.choice = new Random(seed ^ 0xa4093822);
    this.reception = new Random(seed ^ 0x299f31d0);
    this.forgetting = new Random(seed ^ 0x452821e6);
    this.steering = new Random(seed ^ 0x082efa98);
    this.audience = new Random(seed ^ 0x5bd1e995);
    this.globalAudience = globalSlots ? new Random(seed ^ 0xc2b2ae35) : null;
    this.globalSlots = globalSlots;
    this.selected = globalSlots ? new Uint8Array(P.people) : null;
    this.localDrawn = 0;
    this.rng = {world, schedule: this.schedule, motion: this.motion, choice: this.choice,
      reception: this.reception, forgetting: this.forgetting, steering: this.steering, audience: this.audience};
    this.limit = P.radius * this.reach;
    this.moving = movement;
    this.all = listeners === 'all';
    // The first n draws are part of the original seeding scheme.
    for (let i = 0; i < n; i++) world.next();
    const indices = Uint16Array.from({length: n}, (_, j) => j), pool = new Uint16Array(n);
    for (let id = 0; id < P.people; id++) {
      this.space.place(id, world);
      pool.set(indices);
      const memory = new Uint16Array(P.memory), knows = new Uint8Array(n);
      for (let j = 0; j < P.memory; j++) {
        const m = j + Math.floor(world.next() * (n - j));
        memory[j] = pool[m]; pool[m] = pool[j];
        knows[memory[j]] = 1;
      }
      const p = new Person(this, id, memory, knows);
      this.rebuild(p);
      this.people.push(p);
    }
    // With no movement the neighbor list is fixed; the random permutation is not.
    this.fixed = this.moving || this.all ? null : this.people.map(p => {
      const count = this.space.neighbors(p.id, this.limit, this.ids);
      return this.ids.slice(0, count);
    });
  }

  // Compatibility for callers explicitly requesting the entire table. Neither
  // simulation nor analysis needs it: counterpoints use only within-issue pairs.
  get similarity() {
    if (!this._similarity) {
      const {n, k, X} = this, matrix = new Float64Array(n * n);
      for (let i = 0; i < n; i++) {
        matrix[i * n + i] = 1;
        for (let j = 0; j < i; j++) {
          let dot = 0;
          for (let d = 0; d < k; d++) dot += X[i * k + d] * X[j * k + d];
          matrix[i * n + j] = matrix[j * n + i] = Math.fround(dot);
        }
      }
      this._similarity = matrix;
    }
    return this._similarity;
  }

  coherence(p) { return p.length / P.memory; }

  // Exact reference sum in memory order. Required for magnitudes and ties.
  rebuild(p) {
    const {vectors: x, k} = this.data, {vector: sum, memory} = p;
    sum.fill(0);
    // Load and store sum[d] once per eight rows. Keep + left-associative.
    let i = 0;
    for (; i + 7 < P.memory; i += 8) {
      const a = memory[i] * k, b = memory[i + 1] * k, c = memory[i + 2] * k, e = memory[i + 3] * k;
      const f = memory[i + 4] * k, g = memory[i + 5] * k, h = memory[i + 6] * k, j = memory[i + 7] * k;
      for (let d = 0; d < k; d++) {
        sum[d] = sum[d] + x[a + d] + x[b + d] + x[c + d] + x[e + d] + x[f + d] + x[g + d] + x[h + d] + x[j + d];
      }
    }
    for (; i < P.memory; i++) {
      const offset = memory[i] * k;
      for (let d = 0; d < k; d++) sum[d] += x[offset + d];
    }
    let norm = 0;
    for (let d = 0; d < k; d++) norm += sum[d] * sum[d];
    p.norm = Math.sqrt(norm);
    p.changes = 0;
  }

  dot(p, statement) {
    const {vectors, k} = this.data, offset = statement * k, sum = p.vector;
    let t = 0;
    for (let d = 0; d < k; d++) t += sum[d] * vectors[offset + d];
    return t;
  }

  cosine(p, statement) {
    if (p.changes) this.rebuild(p);
    return p.norm / P.memory <= EPSILON ? 0 : this.dot(p, statement) / p.norm;
  }

  accepts(p, statement, externalDraw = null) {
    if (this.beta !== null) {
      const u = this.reception.next();
      // The slope of the logistic function is bounded by |beta|/4. Only
      // shortcut a draw well outside the possible rounding error (README).
      if (p.changes && Math.abs(this.beta) <= 40) {
        let norm = 0;
        for (let d = 0; d < this.data.k; d++) norm += p.vector[d] * p.vector[d];
        if (norm >= 1) {
          const c = this.dot(p, statement) / Math.sqrt(norm);
          const prob = 1 / (1 + Math.exp(-this.beta * c));
          if (Math.abs(u - prob) > 1e-6) return u < prob;
        }
      }
      return u < 1 / (1 + Math.exp(-this.beta * this.cosine(p, statement)));
    }
    // The sign alone decides outside this conservative band (see README).
    const t = this.dot(p, statement);
    if (Math.abs(t) > 1e-7) return t > 0;
    const c = this.cosine(p, statement);
    if (Math.abs(c) > EPSILON) return c > 0;
    if (externalDraw !== null) return externalDraw < .5;
    if (this.window) this.window.ties++;
    return this.reception.next() < .5;
  }

  offer(p, statement, replacement, tie) {
    if (this.beta !== null) throw new Error('N6 requires sign acceptance');
    if (!this.accepts(p, statement, tie)) return 'rejected';
    if (p.knows[statement]) return 'known';
    const issue = this.issues[statement];
    const present = this.people.some(q => q.memory.some(i => this.issues[i] === issue));
    this.learn(p, statement, replacement);
    return present ? 'learned' : 'return';
  }

  learn(p, statement, replacement = null) {
    const {vectors, k} = this.data, {memory, knows, vector: sum} = p;
    const slot = Math.floor((replacement ?? this.forgetting.next()) * P.memory), old = memory[slot];
    knows[old] = 0; knows[statement] = 1;
    // splice then append, not replacement in place: choice indexes this order.
    memory.copyWithin(slot, slot + 1);
    memory[P.memory - 1] = statement;
    if (++p.changes >= 256 || k > 23 || P.memory > 120) this.rebuild(p);
    else {
      const a = statement * k, b = old * k;
      for (let d = 0; d < k; d++) sum[d] += vectors[a + d] - vectors[b + d];
    }
    if (replacement === null) this.stats.learned++;
  }

  choose(p) {
    const draw = this.choice.next();  // exactly one draw, even for a single candidate
    const memory = p.memory, rejected = p.heard;
    p.heard = null;
    const window = this.window;
    if (rejected === null) return {statement: memory[Math.floor(draw * P.memory)], replyTo: null};
    if (window) window.pending++;
    if (!this.reply) {
      if (window) {
        const issue = this.issues[rejected];
        if (memory.some(s => s !== rejected && this.issues[s] === issue)) {
          window.eligible++;
          window.declined++;
        } else window.noAlternative++;
      }
      return {statement: memory[Math.floor(draw * P.memory)], replyTo: null};
    }
    const {topic, row, col, angle2, opposed} = this.replies;
    const issue = topic[rejected], base = row[rejected], ids = this.candidates, w = this.weights;
    let count = 0, min = Infinity;
    for (let j = 0; j < P.memory; j++) {
      const statement = memory[j];
      if (topic[statement] !== issue || statement === rejected) continue;
      const t = angle2[base + col[statement]];
      ids[count] = statement; w[count++] = t;
      if (t < min) min = t;
    }
    if (!count) {
      if (window) window.noAlternative++;
      return {statement: memory[Math.floor(draw * P.memory)], replyTo: null};
    }
    if (window) window.eligible++;
    if (this.replyGate && this.replyGate.next() >= this.replyProbability) {
      if (window) window.declined++;
      return {statement: memory[Math.floor(draw * P.memory)], replyTo: null};
    }
    let i = 0;
    if (this.uniformReply) i = Math.floor(draw * count);
    else if (count > 1) {
      if (p.changes) this.rebuild(p);
      const length = Math.min(1 - 1e-9, Math.max(1e-9, p.norm / P.memory));
      const variance = -2 * Math.log(length);
      let total = 0;
      for (let j = 0; j < count; j++) {
        w[j] = Math.exp(-(w[j] - min) / (2 * variance));
        total += w[j];
      }
      let u = draw * total;
      while (i < count - 1 && u >= w[i]) u -= w[i++];
    }
    this.stats.replies++;
    const isOpposed = opposed[base + col[ids[i]]];
    this.opposed += isOpposed;
    if (window) {
      window.replies++;
      window.opposed += isOpposed;
    }
    return {statement: ids[i], replyTo: rejected};
  }

  drawAudience(speaker) {
    const ids = this.ids;
    if (this.all) {
      ids.set(others[speaker]);
      return P.people - 1;
    }
    let count;
    if (this.fixed) {
      const list = this.fixed[speaker];
      ids.set(list);
      count = list.length;
    } else count = this.space.neighbors(speaker, this.limit, ids);
    const n = Math.min(count, this.listeners - this.globalSlots);
    for (let i = 0; i < n; i++) {
      const j = i + Math.floor(this.audience.next() * (count - i));
      const tmp = ids[i]; ids[i] = ids[j]; ids[j] = tmp;
    }
    if (this.globalAudience) {
      this.localDrawn = n;
      const selected = this.selected, pool = others[speaker];
      selected.fill(0);
      for (let i = 0; i < n; i++) selected[ids[i]] = 1;
      // Rejection sampling is uniform over agents not already selected.
      // Some of those agents may be within the local radius.
      for (let i = n; i < this.listeners; i++) {
        let id;
        do id = pool[Math.floor(this.globalAudience.next() * pool.length)]; while (selected[id]);
        selected[id] = 1;
        ids[i] = id;
      }
      return this.listeners;
    }
    return n;
  }

  listen(p, statement, speaker) {
    const ok = this.accepts(p, statement);
    if (ok) {
      if (!p.knows[statement]) this.learn(p, statement);
      this.stats.accepted++;
    } else {
      p.heard = statement;
      this.stats.rejected++;
    }
    this.stats.hearings++;
    if (this.moving) this.space.follow(p.id, speaker.id, ok, this.steering);
    return ok;
  }

  // With a callback, deliver() gives the observer control of each reaction as
  // before. The batch loop uses the same drawAudience and listen operations
  // directly to avoid creating a closure for each hearing.
  utter(onHear) {
    const speaker = this.people[Math.floor(this.schedule.next() * P.people)];
    const {space} = this, id = speaker.id;
    if (this.moving) {
      const dx = this.motion.normal(), dy = this.motion.normal();
      space.move(id, reflect(space.x[id] + P.randomStep * dx), reflect(space.y[id] + P.randomStep * dy));
    }
    const event = this.choose(speaker);
    this.stats.messages++;
    event.speaker = speaker;
    if (onHear) event.deliver = () => {
      const n = this.drawAudience(id);
      for (let i = 0; i < n; i++) {
        const p = this.people[this.ids[i]];
        onHear(p, event.statement, () => this.listen(p, event.statement, speaker));
      }
    };
    return event;
  }

  snapshot() {
    return this.people.map(({id, memory}) => ({
      x: +this.space.x[id].toFixed(4), y: +this.space.y[id].toFixed(4), m: [...memory],
    }));
  }
}
