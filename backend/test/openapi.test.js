// Checks that the OpenAPI document describes every route the app serves.

process.env.CLIENT_URL = 'http://localhost:5173';

const { describe, it, before, after } = require('node:test');
const assert = require('node:assert/strict');
const createApp = require('../app');
const employeeRoutes = require('../routes/employeeRoutes');

// Routes registered on the app or on the employee router (mounted at /api/employees).
// Returns "METHOD /openapi/path" strings.
const routesFromRouter = (stack, prefix) => {
  const found = [];
  stack.forEach((layer) => {
    if (!layer.route) return;
    const path = `${prefix}${layer.route.path}`.replace(/\/$/, '') || '/';
    const openApiPath = path.replace(/:([A-Za-z_]+)/g, '{$1}');
    Object.keys(layer.route.methods).forEach((method) => {
      found.push(`${method.toUpperCase()} ${openApiPath}`);
    });
  });
  return found;
};

const operationsInSpec = (spec) => {
  const found = [];
  Object.entries(spec.paths).forEach(([path, item]) => {
    Object.keys(item)
      .filter((key) => ['get', 'put', 'post', 'delete', 'patch'].includes(key))
      .forEach((method) => found.push(`${method.toUpperCase()} ${path}`));
  });
  return found;
};

describe('OpenAPI documentation', () => {
  let app;
  let srv;
  let base;
  let spec;

  before(async () => {
    app = createApp();
    srv = await new Promise((resolve) => {
      const s = app.listen(0, '127.0.0.1', () => resolve(s));
    });
    base = `http://127.0.0.1:${srv.address().port}`;
    spec = await (await fetch(`${base}/api-docs.json`)).json();
  });

  after(async () => {
    await new Promise((resolve) => srv.close(resolve));
  });

  it('GET /api-docs.json returns an OpenAPI 3 document', async () => {
    const res = await fetch(`${base}/api-docs.json`);
    assert.equal(res.status, 200);
    assert.match(res.headers.get('content-type'), /application\/json/);
    assert.match(spec.openapi, /^3\.0\./);
    assert.equal(spec.info.title, 'Personal Details API');
  });

  it('lists every route the API serves, and nothing else', () => {
    // App-level routes (health check, /api-docs.json) and the employee router mounted at /api/employees.
    // The documentation routes describe the API, so they are not part of it.
    const appRoutes = routesFromRouter(app.router.stack, '')
      .filter((route) => !route.includes('/api-docs'));
    const apiRoutes = [
      ...appRoutes,
      ...routesFromRouter(employeeRoutes.stack, '/api/employees'),
    ];
    assert.ok(apiRoutes.length >= 5, 'the router exposes the expected routes');
    assert.deepEqual(
      [...operationsInSpec(spec)].sort(),
      [...apiRoutes].sort(),
      'each route in the app has one operation in the spec, and every operation has a route'
    );
  });

  it('documents the employee routes and their status codes', () => {
    assert.ok(spec.paths['/api/employees'].get, 'GET /api/employees');
    assert.ok(spec.paths['/api/employees'].post, 'POST /api/employees');
    assert.ok(spec.paths['/api/employees/{id}'].get, 'GET /api/employees/{id}');
    assert.ok(spec.paths['/api/employees/{id}'].put, 'PUT /api/employees/{id}');
    assert.ok(spec.paths['/api/employees/{id}'].delete, 'DELETE /api/employees/{id}');
    assert.ok(spec.paths['/'].get, 'GET /');

    assert.ok(spec.paths['/api/employees'].post.responses['201']);
    assert.ok(spec.paths['/api/employees'].post.responses['409']);
    assert.ok(spec.paths['/api/employees/{id}'].get.responses['400']);
    assert.ok(spec.paths['/api/employees/{id}'].put.responses['404']);
  });

  it('every operation has a unique operationId and a response', () => {
    const ids = [];
    Object.values(spec.paths).forEach((item) => {
      Object.values(item)
        .filter((op) => op && typeof op === 'object' && op.operationId)
        .forEach((op) => {
          assert.ok(Object.keys(op.responses).length > 0, `${op.operationId} has responses`);
          ids.push(op.operationId);
        });
    });
    assert.equal(new Set(ids).size, ids.length);
  });

  it('serves the Swagger UI at /api-docs', async () => {
    const res = await fetch(`${base}/api-docs/`);
    assert.equal(res.status, 200);
    const html = await res.text();
    assert.match(html, /swagger-ui/i);
    assert.match(html, /swagger-ui-init\.js/);
  });
});
