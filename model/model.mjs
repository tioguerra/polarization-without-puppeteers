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
const ALL_PEOPLE_REACH = 99;   // large enough for a circle to cover the whole space from anywhere

// Seeded generator (mulberry32), with Box-Muller normals.
class Random {
  constructor(seed) { this.state = seed >>> 0; this.spare = null; }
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

export class Model {
  /**
   * catalog: {vectors: Float64Array(n * k) of unit vectors, k, issues: issue of each statement}
   * options: reach (conversation radii), listeners (number, or 'all'), reply (counterpoints on or off),
   *          movement (on or off), beta (null for the sign rule, or the steepness of gradual acceptance), seed
   */
  constructor(catalog, {reach, listeners = 20, reply = true, movement = true, beta = null, seed}) {
    const p = PARAMETERS;
    this.X = catalog.vectors; this.k = catalog.k; this.issues = catalog.issues; this.n = this.issues.length;
    this.reach = listeners === 'all' ? ALL_PEOPLE_REACH : reach;
    this.listeners = listeners; this.reply = reply; this.beta = beta;
    this.step = movement ? p.step : 0; this.randomStep = movement ? p.randomStep : 0;

    // Similarity (cosine) between every pair of statements, used to choose counterpoints.
    const n = this.n, k = this.k, S = this.similarity = new Float64Array(n * n);
    for (let i = 0; i < n; i++) {
      S[i * n + i] = 1;
      for (let j = 0; j < i; j++) {
        let s = 0;
        for (let d = 0; d < k; d++) s += this.X[i * k + d] * this.X[j * k + d];
        S[i * n + j] = S[j * n + i] = Math.fround(s);
      }
    }

    // One random stream per role, so that a change in one rule does not shift the draws of the others.
    this.rng = {
      world: new Random(seed ^ 0x243f6a88), schedule: new Random(seed ^ 0x13198a2e), motion: new Random(seed ^ 0x03707344),
      choice: new Random(seed ^ 0xa4093822), reception: new Random(seed ^ 0x299f31d0), forgetting: new Random(seed ^ 0x452821e6),
      steering: new Random(seed ^ 0x082efa98), audience: new Random(seed ^ 0x5bd1e995),
    };
    for (let i = 0; i < n; i++) this.rng.world.next();   // part of the seeding scheme: do not remove

    // Grid of cells of the size of the minimum distance, to find who is too close.
    this.cell = p.minDistance; this.width = Math.ceil(p.side / this.cell) + 3;
    this.grid = Array.from({length: this.width ** 2}, () => []);

    this.stats = {messages: 0, replies: 0, hearings: 0, accepted: 0, rejected: 0, learned: 0};
    this.people = [];
    for (let id = 0; id < p.people; id++) {
      let x, y;
      do { x = this.rng.world.next() * p.side; y = this.rng.world.next() * p.side; } while (!this._free(null, x, y));
      const pool = Array.from({length: n}, (_, j) => j), memory = [];
      for (let j = 0; j < p.memory; j++) {
        const m = j + Math.floor(this.rng.world.next() * (n - j));
        [pool[j], pool[m]] = [pool[m], pool[j]];
        memory.push(pool[j]);
      }
      const person = {id, x, y, memory, heard: null, sum: new Float64Array(k), length: 0, knows: new Uint8Array(n)};
      for (const o of memory) person.knows[o] = 1;
      this._sum(person);
      this.people.push(person);
      this.grid[this._cell(x, y)].push(person);
    }
  }

  // ---- values ----

  _sum(person) {
    const s = person.sum, k = this.k;
    s.fill(0);
    for (const o of person.memory) for (let d = 0, j = o * k; d < k; d++, j++) s[d] += this.X[j];
    let norm = 0;
    for (let d = 0; d < k; d++) norm += s[d] * s[d];
    person.length = Math.sqrt(norm);
  }

  // Length of the mean vector: 1 when all remembered statements point the same way.
  coherence(person) { return person.length / person.memory.length; }

  // Cosine between the values of a person and a statement.
  cosine(person, statement) {
    const s = person.sum, k = this.k;
    let t = 0;
    for (let d = 0, j = statement * k; d < k; d++, j++) t += s[d] * this.X[j];
    return this.coherence(person) <= EPSILON ? 0 : t / person.length;
  }

  // ---- social space ----

  _cell(x, y) { return (Math.floor(x / this.cell) + 1) * this.width + Math.floor(y / this.cell) + 1; }

  _free(person, x, y) {
    const c = this._cell(x, y), limit = PARAMETERS.minDistance ** 2;
    for (let i = -this.width; i <= this.width; i += this.width) for (let j = -1; j <= 1; j++) for (const q of this.grid[c + i + j] ?? []) {
      if (q === person) continue;
      const dx = q.x - x, dy = q.y - y;
      if (dx * dx + dy * dy < limit) return false;
    }
    return true;
  }

  // A step happens only if the destination is free.
  _move(person, x, y) {
    if (!this._free(person, x, y)) return;
    const from = this._cell(person.x, person.y), to = this._cell(x, y);
    if (from !== to) { const g = this.grid[from]; g.splice(g.indexOf(person), 1); this.grid[to].push(person); }
    person.x = x; person.y = y;
  }

  _reflect(value) {
    const side = PARAMETERS.side;
    const remainder = value >= 0 && value <= side ? (value + 2 * side) - 2 * side : ((value % (2 * side)) + 2 * side) % (2 * side);
    return remainder > side ? 2 * side - remainder : remainder;
  }

  // ---- speaking and listening ----

  // After a rejection, the next utterance is a counterpoint: a remembered statement on the same issue, weighted by a
  // Gaussian of its angle to the exact opposite of the rejected one. Otherwise, any remembered statement.
  _choose(person) {
    const rejected = person.heard;
    person.heard = null;
    const any = () => ({statement: person.memory[Math.floor(this.rng.choice.next() * person.memory.length)], replyTo: null});
    if (rejected === null || !this.reply) return any();
    const options = person.memory.filter(o => o !== rejected && this.issues[o] === this.issues[rejected]);
    if (!options.length) return any();
    const length = Math.min(1 - 1e-9, Math.max(1e-9, this.coherence(person))), variance = -2 * Math.log(length);
    const squared = options.map(o => (Math.PI - Math.acos(Math.max(-1, Math.min(1, this.similarity[o * this.n + rejected])))) ** 2);
    const lowest = Math.min(...squared), weights = squared.map(t => Math.exp(-(t - lowest) / (2 * variance)));
    let u = this.rng.choice.next() * weights.reduce((a, b) => a + b, 0), i = 0;
    while (i < weights.length - 1 && u >= weights[i]) u -= weights[i++];
    return {statement: options[i], replyTo: rejected};
  }

  // Returns true if the listener accepts the statement.
  _listen(listener, statement, speaker) {
    const cosine = this.cosine(listener, statement);
    const accepts = this.beta === null
      ? (Math.abs(cosine) <= EPSILON ? this.rng.reception.next() < .5 : cosine > 0)
      : this.rng.reception.next() < 1 / (1 + Math.exp(-this.beta * cosine));
    if (accepts) {
      if (!listener.knows[statement]) {   // a new statement takes the place of a random one
        const old = listener.memory.splice(Math.floor(this.rng.forgetting.next() * listener.memory.length), 1)[0];
        listener.knows[old] = 0; listener.knows[statement] = 1; listener.memory.push(statement);
        this._sum(listener); this.stats.learned++;
      }
    } else listener.heard = statement;
    this.stats.hearings++; this.stats[accepts ? 'accepted' : 'rejected']++;
    const dx = speaker.x - listener.x, dy = speaker.y - listener.y, distance = Math.hypot(dx, dy);
    if (distance > EPSILON && this.step) {
      const length = (accepts ? 1 : -1) * Math.min(this.step, distance);
      const angle = this.rng.steering.normal() * PARAMETERS.stepAngleSd * Math.PI / 180, c = Math.cos(angle), s = Math.sin(angle);
      this._move(listener, this._reflect(listener.x + length * (c * dx - s * dy) / distance), this._reflect(listener.y + length * (s * dx + c * dy) / distance));
    }
    return accepts;
  }

  _audience(speaker) {
    const limit = PARAMETERS.radius * this.reach;
    const near = this.people.filter(q => q !== speaker && Math.hypot(q.x - speaker.x, q.y - speaker.y) <= limit);
    if (this.listeners === 'all') return near;
    const n = Math.min(this.listeners, near.length);
    for (let i = 0; i < n; i++) { const j = i + Math.floor(this.rng.audience.next() * (near.length - i)); [near[i], near[j]] = [near[j], near[i]]; }
    return near.slice(0, n);
  }

  // One utterance. `onHear(listener, outcome)` is called for each listener before and after they react.
  utter(onHear) {
    const speaker = this.people[Math.floor(this.rng.schedule.next() * this.people.length)];
    const dx = this.rng.motion.normal(), dy = this.rng.motion.normal();
    this._move(speaker, this._reflect(speaker.x + this.randomStep * dx), this._reflect(speaker.y + this.randomStep * dy));
    const {statement, replyTo} = this._choose(speaker);
    this.stats.messages++;
    if (replyTo !== null) this.stats.replies++;
    const announce = () => { for (const listener of this._audience(speaker)) onHear(listener, statement, () => this._listen(listener, statement, speaker)); };
    return {speaker, statement, replyTo, deliver: announce};
  }
}
