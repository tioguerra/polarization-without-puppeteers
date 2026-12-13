import assert from 'node:assert/strict';
import {test} from 'node:test';
import {Model, PARAMETERS} from '../model/model.mjs';

// The public step-by-step API remains usable independently of the batch CLI.
test('a model can deliver an utterance without an eager dense similarity matrix', () => {
  const n = PARAMETERS.memory + 1;
  const catalog = {vectors: new Float64Array(n).fill(1), k: 1, issues: Array(n).fill('topic')};
  const model = new Model(catalog, {seed: 40203, reach: 20, listeners: 5, reply: false});
  assert.equal(Object.hasOwn(model, 'similarity'), false);
  let heard = 0;
  const u = model.utter((p, statement, react) => {
    assert.equal(model.coherence(p), 1);
    assert.equal(model.cosine(p, statement), 1);
    assert.equal(react(), true);
    assert.ok(Number.isFinite(p.x) && Number.isFinite(p.y));
    heard++;
  });
  assert.equal(u.replyTo, null);
  assert.equal(heard, 0);
  u.deliver();
  assert.equal(heard, 5);
  assert.equal(model.stats.accepted, 5);
  assert.equal(model.similarity[0], 1);
});
