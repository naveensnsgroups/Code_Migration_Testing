// Kept in its own file: the rate limiter counts per app instance, and each test file runs in its own process.
const { describe, it, before, after } = require('node:test');
const assert = require('node:assert/strict');
const { stubModel, startServer, stopServer, baseUrl } = require('./helpers');

describe('rate limit on /api', () => {
  let server;
  let url;

  before(async () => {
    server = await startServer();
    url = baseUrl(server);
  });
  after(() => stopServer(server));

  it('allows 100 requests per 15 minutes, then returns 429', async (t) => {
    stubModel(t);
    for (let i = 0; i < 100; i += 1) {
      const res = await fetch(`${url}/api/employees`);
      assert.equal(res.status, 200, `request ${i + 1} should pass`);
    }
    const res = await fetch(`${url}/api/employees`);
    assert.equal(res.status, 429);
    assert.deepEqual(await res.json(), { success: false, message: 'Too many requests, please try again later.' });
    assert.ok(res.headers.get('ratelimit-policy'), 'standard RateLimit headers are sent');
    assert.equal(res.headers.get('x-ratelimit-limit'), null, 'legacy headers are off');
  });

  it('does not limit routes outside /api', async () => {
    const res = await fetch(`${url}/`);
    assert.equal(res.status, 200);
  });
});
