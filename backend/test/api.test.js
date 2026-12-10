// API behaviour tests. They run without a database: the Employee model methods
// are stubbed with node:test mocks, so no MongoDB connection is opened.

process.env.CLIENT_URL = 'http://localhost:5173';
process.env.NODE_ENV = 'development';

const { describe, it, before, after, afterEach, mock } = require('node:test');
const assert = require('node:assert/strict');
const createApp = require('../app');
const Employee = require('../models/Employee');

const VALID_ID = '665f1c2e9b1d4a0012ab34cd';

const validEmployee = {
  fullName: 'Asha Kumar',
  employeeId: 'EMP001',
  email: 'Asha.Kumar@snsgroups.com',
  phone: '9876543210',
  department: 'IT',
  gender: 'Female',
  dateOfBirth: '1990-05-14',
  joinDate: '2024-01-15',
  address: '1 Test Street',
  position: 'Engineer',
};

// Start the app on a random port and return a base URL plus a close function.
const start = async (app) => {
  const server = await new Promise((resolve) => {
    const s = app.listen(0, '127.0.0.1', () => resolve(s));
  });
  const { port } = server.address();
  return {
    base: `http://127.0.0.1:${port}`,
    close: () => new Promise((resolve) => server.close(resolve)),
  };
};

// Minimal chainable stand-in for Employee.find().sort().skip().limit()
const fakeFind = (docs, seen) => () => {
  const chain = {
    sort() { return chain; },
    skip(n) { seen.skip = n; return chain; },
    limit(n) { seen.limit = n; return Promise.resolve(docs); },
  };
  return chain;
};

const json = async (res) => ({ status: res.status, body: await res.json() });

describe('API routes (no database)', () => {
  let app;
  let srv;

  before(async () => {
    app = createApp();
    srv = await start(app);
  });

  after(async () => {
    await srv.close();
  });

  afterEach(() => {
    mock.restoreAll();
  });

  it('GET / returns the health message', async () => {
    const { status, body } = await json(await fetch(`${srv.base}/`));
    assert.equal(status, 200);
    assert.deepEqual(body, { success: true, message: 'Personal Details API is running.' });
  });

  it('GET /api/employees returns the page shape with pagination', async () => {
    const docs = [{ fullName: 'A' }, { fullName: 'B' }];
    const seen = {};
    mock.method(Employee, 'find', fakeFind(docs, seen));
    mock.method(Employee, 'countDocuments', async () => 25);

    const { status, body } = await json(await fetch(`${srv.base}/api/employees?page=2&limit=10`));
    assert.equal(status, 200);
    assert.deepEqual(body, { success: true, count: 2, total: 25, page: 2, pages: 3, data: docs });
    assert.equal(seen.skip, 10);
    assert.equal(seen.limit, 10);
  });

  it('GET /api/employees uses page 1 and limit 50 by default and caps limit at 100', async () => {
    const seen = {};
    mock.method(Employee, 'find', fakeFind([], seen));
    mock.method(Employee, 'countDocuments', async () => 0);

    await fetch(`${srv.base}/api/employees`);
    assert.equal(seen.skip, 0);
    assert.equal(seen.limit, 50);

    await fetch(`${srv.base}/api/employees?limit=500&page=0`);
    assert.equal(seen.skip, 0);
    assert.equal(seen.limit, 100);
  });

  it('GET /api/employees accepts operator-style query strings and falls back to the defaults', async () => {
    const seen = {};
    mock.method(Employee, 'find', fakeFind([], seen));
    mock.method(Employee, 'countDocuments', async () => 0);

    const res = await fetch(`${srv.base}/api/employees?page[$gt]=5&limit[$ne]=1`);
    assert.equal(res.status, 200);
    assert.equal(seen.skip, 0);
    assert.equal(seen.limit, 50);
  });

  it('keeps the Express 4 "extended" query parser (Express 5 defaults to "simple")', () => {
    assert.equal(app.get('query parser'), 'extended');
  });

  it('GET /api/employees/:id rejects an invalid id with 400', async () => {
    const { status, body } = await json(await fetch(`${srv.base}/api/employees/not-an-id`));
    assert.equal(status, 400);
    assert.deepEqual(body, { success: false, message: 'Invalid employee ID format' });
  });

  it('GET /api/employees/:id returns 404 when missing and 200 when found', async () => {
    mock.method(Employee, 'findById', async () => null);
    let r = await json(await fetch(`${srv.base}/api/employees/${VALID_ID}`));
    assert.equal(r.status, 404);
    assert.deepEqual(r.body, { success: false, message: 'Employee not found' });

    mock.restoreAll();
    mock.method(Employee, 'findById', async () => ({ _id: VALID_ID, fullName: 'Asha' }));
    r = await json(await fetch(`${srv.base}/api/employees/${VALID_ID}`));
    assert.equal(r.status, 200);
    assert.deepEqual(r.body, { success: true, data: { _id: VALID_ID, fullName: 'Asha' } });
  });

  it('POST /api/employees with an empty body lists every required field', async () => {
    const res = await fetch(`${srv.base}/api/employees`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: '{}',
    });
    const { status, body } = await json(res);
    assert.equal(status, 400);
    assert.equal(body.success, false);
    assert.equal(
      body.message,
      'Full name is required, Employee ID is required, Email is required, Phone number is required'
    );
    assert.ok(body.errors, 'validation errors include the Zod error tree');
  });

  it('POST /api/employees without a JSON body gives the same validation result as {}', async () => {
    const noBody = await json(await fetch(`${srv.base}/api/employees`, { method: 'POST' }));
    const textBody = await json(await fetch(`${srv.base}/api/employees`, {
      method: 'POST',
      headers: { 'Content-Type': 'text/plain' },
      body: 'hello',
    }));
    assert.equal(noBody.status, 400);
    assert.equal(noBody.body.message, 'Full name is required, Employee ID is required, Email is required, Phone number is required');
    assert.deepEqual(textBody, noBody);
  });

  it('POST /api/employees rejects malformed JSON with a 400', async () => {
    const { status, body } = await json(await fetch(`${srv.base}/api/employees`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: '{"fullName": ',
    }));
    assert.equal(status, 400);
    assert.equal(body.success, false);
  });

  it('POST /api/employees rejects bodies over 10kb with a 413', async () => {
    const { status, body } = await json(await fetch(`${srv.base}/api/employees`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ address: 'x'.repeat(11 * 1024) }),
    }));
    assert.equal(status, 413);
    assert.equal(body.success, false);
  });

  it('POST /api/employees creates the employee with only whitelisted, normalised fields', async () => {
    let received;
    mock.method(Employee, 'create', async (data) => {
      received = data;
      return { _id: VALID_ID, ...data };
    });

    const { status, body } = await json(await fetch(`${srv.base}/api/employees`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...validEmployee, role: 'admin', __v: 9 }),
    }));

    assert.equal(status, 201);
    assert.equal(body.success, true);
    assert.equal(body.message, 'Employee created successfully');
    assert.equal(body.data._id, VALID_ID);
    assert.equal(received.email, 'asha.kumar@snsgroups.com');
    assert.equal(received.role, undefined);
    assert.equal(received.__v, undefined);
  });

  it('POST /api/employees returns 409 naming the field on a duplicate key', async () => {
    mock.method(Employee, 'create', async () => {
      const err = new Error('E11000 duplicate key');
      err.code = 11000;
      err.keyValue = { email: 'asha.kumar@snsgroups.com' };
      throw err;
    });

    const { status, body } = await json(await fetch(`${srv.base}/api/employees`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(validEmployee),
    }));
    assert.equal(status, 409);
    assert.deepEqual(body, { success: false, message: 'email already exists' });
  });

  it('PUT /api/employees/:id rejects an invalid id with 400', async () => {
    const { status, body } = await json(await fetch(`${srv.base}/api/employees/bad`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(validEmployee),
    }));
    assert.equal(status, 400);
    assert.deepEqual(body, { success: false, message: 'Invalid employee ID format' });
  });

  it('PUT /api/employees/:id returns 404 when missing and 200 when updated', async () => {
    mock.method(Employee, 'findByIdAndUpdate', async () => null);
    let r = await json(await fetch(`${srv.base}/api/employees/${VALID_ID}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(validEmployee),
    }));
    assert.equal(r.status, 404);
    assert.deepEqual(r.body, { success: false, message: 'Employee not found' });

    mock.restoreAll();
    mock.method(Employee, 'findByIdAndUpdate', async (id, data) => ({ _id: id, ...data }));
    r = await json(await fetch(`${srv.base}/api/employees/${VALID_ID}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(validEmployee),
    }));
    assert.equal(r.status, 200);
    assert.equal(r.body.success, true);
    assert.equal(r.body.message, 'Employee updated successfully');
    assert.equal(r.body.data._id, VALID_ID);
  });

  it('PUT /api/employees/:id returns 409 on a duplicate key', async () => {
    mock.method(Employee, 'findByIdAndUpdate', async () => {
      const err = new Error('E11000 duplicate key');
      err.code = 11000;
      err.keyValue = { employeeId: 'EMP001' };
      throw err;
    });
    const { status, body } = await json(await fetch(`${srv.base}/api/employees/${VALID_ID}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(validEmployee),
    }));
    assert.equal(status, 409);
    assert.deepEqual(body, { success: false, message: 'employeeId already exists' });
  });

  it('PUT /api/employees/:id validates the body before the id check', async () => {
    const { status, body } = await json(await fetch(`${srv.base}/api/employees/${VALID_ID}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ fullName: '123' }),
    }));
    assert.equal(status, 400);
    assert.match(body.message, /Full name must contain only letters and spaces/);
  });

  it('DELETE /api/employees/:id returns 400, 404 and 200 as before', async () => {
    let r = await json(await fetch(`${srv.base}/api/employees/nope`, { method: 'DELETE' }));
    assert.equal(r.status, 400);
    assert.deepEqual(r.body, { success: false, message: 'Invalid employee ID format' });

    mock.method(Employee, 'findByIdAndDelete', async () => null);
    r = await json(await fetch(`${srv.base}/api/employees/${VALID_ID}`, { method: 'DELETE' }));
    assert.equal(r.status, 404);
    assert.deepEqual(r.body, { success: false, message: 'Employee not found' });

    mock.restoreAll();
    mock.method(Employee, 'findByIdAndDelete', async () => ({ _id: VALID_ID }));
    r = await json(await fetch(`${srv.base}/api/employees/${VALID_ID}`, { method: 'DELETE' }));
    assert.equal(r.status, 200);
    assert.deepEqual(r.body, { success: true, message: 'Employee deleted successfully' });
  });

  it('unknown routes and methods get the JSON 404 handler', async () => {
    const unknown = await json(await fetch(`${srv.base}/api/unknown`));
    assert.equal(unknown.status, 404);
    assert.deepEqual(unknown.body, { success: false, message: 'Route not found' });

    const wrongMethod = await json(await fetch(`${srv.base}/api/employees`, { method: 'PATCH' }));
    assert.equal(wrongMethod.status, 404);
    assert.deepEqual(wrongMethod.body, { success: false, message: 'Route not found' });
  });

  it('database errors reach the error handler as 500 with the message (non-production)', async () => {
    mock.method(Employee, 'findById', async () => {
      throw new Error('boom');
    });
    const { status, body } = await json(await fetch(`${srv.base}/api/employees/${VALID_ID}`));
    assert.equal(status, 500);
    assert.deepEqual(body, { success: false, message: 'boom' });
  });

  it('hides error details in production', async () => {
    const previous = process.env.NODE_ENV;
    process.env.NODE_ENV = 'production';
    try {
      mock.method(Employee, 'findById', async () => {
        throw new Error('boom');
      });
      const { status, body } = await json(await fetch(`${srv.base}/api/employees/${VALID_ID}`));
      assert.equal(status, 500);
      assert.deepEqual(body, { success: false, message: 'Internal Server Error' });
    } finally {
      process.env.NODE_ENV = previous;
    }
  });

  it('sends the Helmet security headers', async () => {
    const res = await fetch(`${srv.base}/`);
    assert.equal(res.headers.get('x-content-type-options'), 'nosniff');
    assert.ok(res.headers.get('content-security-policy'));
  });

  it('answers CORS preflight for the allowed origin and rejects other origins', async () => {
    const ok = await fetch(`${srv.base}/api/employees`, {
      method: 'OPTIONS',
      headers: {
        Origin: 'http://localhost:5173',
        'Access-Control-Request-Method': 'POST',
        'Access-Control-Request-Headers': 'Content-Type',
      },
    });
    assert.equal(ok.status, 204);
    assert.equal(ok.headers.get('access-control-allow-origin'), 'http://localhost:5173');
    assert.match(ok.headers.get('access-control-allow-methods'), /POST/);

    const denied = await json(await fetch(`${srv.base}/api/employees`, {
      headers: { Origin: 'https://evil.example' },
    }));
    assert.equal(denied.status, 403);
    assert.deepEqual(denied.body, { success: false, message: 'CORS: Origin not allowed' });
  });
});

describe('rate limit', () => {
  it('returns 429 after 100 requests to /api within the window', async () => {
    const srv = await start(createApp());
    try {
      for (let i = 0; i < 100; i += 1) {
        const res = await fetch(`${srv.base}/api/employees/bad-id`);
        await res.arrayBuffer();
      }
      const last = await fetch(`${srv.base}/api/employees/bad-id`);
      assert.equal(last.status, 429);
      assert.deepEqual(await last.json(), {
        success: false,
        message: 'Too many requests, please try again later.',
      });
      assert.equal(last.headers.get('ratelimit-limit'), '100');

      const health = await fetch(`${srv.base}/`);
      assert.equal(health.status, 200, 'the health check is outside /api and is not limited');
    } finally {
      await srv.close();
    }
  });
});
