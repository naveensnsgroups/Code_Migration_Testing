const { describe, it, before, after } = require('node:test');
const assert = require('node:assert/strict');
const express = require('express');
const sanitize = require('../middleware/sanitize');
const { ID, VALID_BODY, stubModel, startServer, stopServer, baseUrl, postJson } = require('./helpers');

const ALLOWED = 'http://localhost:5173';

describe('CORS', () => {
  let server;
  let url;

  before(async () => {
    server = await startServer();
    url = baseUrl(server);
  });
  after(() => stopServer(server));

  it('allows the configured origin', async (t) => {
    stubModel(t);
    const res = await fetch(`${url}/api/employees`, { headers: { origin: ALLOWED } });
    assert.equal(res.status, 200);
    assert.equal(res.headers.get('access-control-allow-origin'), ALLOWED);
  });

  it('allows the configured origin with a trailing slash', async () => {
    const res = await fetch(`${url}/`, { headers: { origin: `${ALLOWED}/` } });
    assert.equal(res.status, 200);
    assert.equal(res.headers.get('access-control-allow-origin'), `${ALLOWED}/`);
  });

  it('rejects another origin with 403 and the CORS message', async () => {
    const res = await fetch(`${url}/api/employees`, { headers: { origin: 'http://evil.example' } });
    assert.equal(res.status, 403);
    assert.deepEqual(await res.json(), { success: false, message: 'CORS: Origin not allowed' });
  });

  it('answers a preflight from the configured origin with 204 and the allowed methods', async () => {
    const res = await fetch(`${url}/api/employees`, {
      method: 'OPTIONS',
      headers: { origin: ALLOWED, 'access-control-request-method': 'POST', 'access-control-request-headers': 'content-type' },
    });
    assert.equal(res.status, 204);
    assert.equal(res.headers.get('access-control-allow-origin'), ALLOWED);
    assert.equal(res.headers.get('access-control-allow-methods'), 'GET,POST,PUT,DELETE');
  });

  it('rejects a preflight from another origin with 403', async () => {
    const res = await fetch(`${url}/api/employees`, {
      method: 'OPTIONS',
      headers: { origin: 'http://evil.example', 'access-control-request-method': 'POST' },
    });
    assert.equal(res.status, 403);
    assert.equal((await res.json()).message, 'CORS: Origin not allowed');
  });

  it('allows requests with no Origin header (curl, mobile apps)', async (t) => {
    stubModel(t);
    const res = await fetch(`${url}/api/employees`);
    assert.equal(res.status, 200);
  });
});

describe('security headers (helmet)', () => {
  let server;
  let url;

  before(async () => {
    server = await startServer();
    url = baseUrl(server);
  });
  after(() => stopServer(server));

  it('sets helmet headers and hides X-Powered-By', async () => {
    const res = await fetch(`${url}/`);
    assert.equal(res.headers.get('x-content-type-options'), 'nosniff');
    assert.ok(res.headers.get('content-security-policy'));
    assert.equal(res.headers.get('x-powered-by'), null);
  });
});

describe('JSON body size limit', () => {
  let server;
  let url;

  before(async () => {
    server = await startServer();
    url = baseUrl(server);
  });
  after(() => stopServer(server));

  it('rejects a body over 10kb with 413', async (t) => {
    stubModel(t);
    const res = await postJson(`${url}/api/employees`, { ...VALID_BODY, address: 'a'.repeat(11000) });
    assert.equal(res.status, 413);
    assert.deepEqual(await res.json(), { success: false, message: 'request entity too large' });
  });

  it('keeps the employee id route working after a rejected body', async (t) => {
    stubModel(t);
    const res = await fetch(`${url}/api/employees/${ID}`);
    assert.equal(res.status, 200);
  });
});

describe('NoSQL injection guard (sanitize middleware)', () => {
  // A small Express 5 app with the same query parser as app.js, so req.query is the real Express 5 getter.
  let server;
  let url;

  before(async () => {
    const app = express();
    app.set('query parser', 'extended');
    app.use(sanitize);
    app.get('/q', (req, res) => res.json({ query: req.query, params: req.params }));
    app.post('/b', express.json(), sanitize, (req, res) => res.json({ body: req.body }));
    server = await new Promise((resolve) => {
      const s = app.listen(0, () => resolve(s));
    });
    url = baseUrl(server);
  });
  after(() => stopServer(server));

  // The middleware on its own. In app.js it runs before express.json(), so it does not clean
  // req.body there (see the note in app.js); validation.test.js covers the body case.
  // Same result as express-mongo-sanitize 2.2.0: the operator key is removed, its parent stays as {}.
  it('removes keys that start with $ or contain a dot from req.query, without a 500', async () => {
    const res = await fetch(`${url}/q?a[$ne]=1&b.c=2&d=3`);
    assert.equal(res.status, 200);
    assert.deepEqual(await res.json(), { query: { a: {}, d: '3' }, params: {} });
  });

  it('removes nested operator keys from req.body', async () => {
    const res = await postJson(`${url}/b`, { a: { $ne: 1 }, 'b.c': 2, d: { e: 'ok' } });
    assert.deepEqual(await res.json(), { body: { a: {}, d: { e: 'ok' } } });
  });

  it('leaves normal query values unchanged', async () => {
    const res = await fetch(`${url}/q?page=2&limit=10`);
    assert.deepEqual(await res.json(), { query: { page: '2', limit: '10' }, params: {} });
  });
});
