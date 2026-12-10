const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const express = require('express');
const mongoSanitize = require('../middleware/mongoSanitize');

// Run the middleware on a fake request whose query is a getter, as in Express 5.
const run = (req) => new Promise((resolve, reject) => {
  mongoSanitize()(req, {}, (err) => (err ? reject(err) : resolve(req)));
});

const requestWithQuery = (query) => {
  const req = { body: undefined, params: {}, headers: {} };
  Object.defineProperty(req, 'query', { get: () => JSON.parse(JSON.stringify(query)), configurable: true });
  return req;
};

describe('mongoSanitize (Express 5 compatible)', () => {
  it('removes keys that start with $ from req.body, recursively and in arrays', async () => {
    const req = await run({
      body: { name: 'a', $where: 'x', nested: { $ne: 1, ok: 2 }, list: [{ $gt: 1, v: 3 }] },
      params: {},
      headers: {},
    });
    assert.deepEqual(req.body, { name: 'a', nested: { ok: 2 }, list: [{ v: 3 }] });
  });

  it('removes keys that contain a dot', async () => {
    const req = await run({ body: { 'a.b': 1, c: 2 }, params: {}, headers: {} });
    assert.deepEqual(req.body, { c: 2 });
  });

  it('replaces req.query with the cleaned copy (the Express 5 getter cannot be assigned)', async () => {
    const req = await run(requestWithQuery({ page: '2', limit: { $ne: '1' }, 'x.y': 'z' }));
    assert.deepEqual(req.query, { page: '2', limit: {} });
    assert.deepEqual(req.query, { page: '2', limit: {} }, 'the replacement persists');
  });

  it('leaves valid input untouched and does not throw when a part is missing', async () => {
    const req = await run({ body: undefined, params: undefined, headers: undefined, query: undefined });
    assert.equal(req.body, undefined);
    assert.equal(req.query, undefined);
  });

  it('inside a real Express 5 app, handlers receive the sanitized req.query', async () => {
    const app = express();
    app.set('query parser', 'extended');
    app.use(mongoSanitize());
    app.get('/echo', (req, res) => res.json({ query: req.query }));

    const server = await new Promise((resolve) => {
      const s = app.listen(0, '127.0.0.1', () => resolve(s));
    });
    try {
      const url = `http://127.0.0.1:${server.address().port}/echo?name=a&filter[$ne]=x&a.b=2&tags[]=1`;
      const res = await fetch(url);
      assert.equal(res.status, 200);
      assert.deepEqual(await res.json(), { query: { name: 'a', filter: {}, tags: ['1'] } });
    } finally {
      await new Promise((resolve) => server.close(resolve));
    }
  });
});
