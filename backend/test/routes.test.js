const { describe, it, before, after } = require('node:test');
const assert = require('node:assert/strict');
const mongoose = require('mongoose');
const {
  ID, MISSING_ID, EMP, VALID_BODY, dupError, stubModel, startServer, stopServer, baseUrl, postJson,
} = require('./helpers');

describe('routes', () => {
  let server;
  let url;

  before(async () => {
    server = await startServer();
    url = baseUrl(server);
  });
  after(() => stopServer(server));

  it('loads the app without connecting to the database', () => {
    assert.equal(mongoose.connection.readyState, 0);
  });

  it('GET / returns the health message', async (t) => {
    stubModel(t);
    const res = await fetch(`${url}/`);
    assert.equal(res.status, 200);
    assert.deepEqual(await res.json(), { success: true, message: 'Personal Details API is running.' });
  });

  describe('GET /api/employees (pagination)', () => {
    it('lists the first page with the default limit of 50, newest first', async (t) => {
      const calls = stubModel(t);
      const res = await fetch(`${url}/api/employees`);
      assert.equal(res.status, 200);
      const body = await res.json();
      assert.deepEqual(
        { success: body.success, count: body.count, total: body.total, page: body.page, pages: body.pages },
        { success: true, count: 1, total: 3, page: 1, pages: 1 },
      );
      assert.deepEqual(body.data, [EMP]);
      assert.deepEqual(calls, [['sort', { createdAt: -1 }], ['skip', 0], ['limit', 50]]);
    });

    it('applies page and limit', async (t) => {
      const calls = stubModel(t);
      const body = await (await fetch(`${url}/api/employees?page=2&limit=1`)).json();
      assert.equal(body.page, 2);
      assert.equal(body.pages, 3);
      assert.deepEqual(calls, [['sort', { createdAt: -1 }], ['skip', 1], ['limit', 1]]);
    });

    it('caps limit at 100 and raises page to at least 1', async (t) => {
      const calls = stubModel(t);
      const body = await (await fetch(`${url}/api/employees?page=0&limit=500`)).json();
      assert.equal(body.page, 1);
      assert.deepEqual(calls, [['sort', { createdAt: -1 }], ['skip', 0], ['limit', 100]]);
    });

    it('falls back to defaults for non-numeric paging values', async (t) => {
      const calls = stubModel(t);
      const body = await (await fetch(`${url}/api/employees?page=abc&limit=xyz`)).json();
      assert.equal(body.page, 1);
      assert.deepEqual(calls, [['sort', { createdAt: -1 }], ['skip', 0], ['limit', 50]]);
    });
  });

  describe('GET /api/employees/:id', () => {
    it('returns one employee', async (t) => {
      stubModel(t);
      const res = await fetch(`${url}/api/employees/${ID}`);
      assert.equal(res.status, 200);
      assert.deepEqual(await res.json(), { success: true, data: EMP });
    });

    it('returns 400 for an invalid id', async (t) => {
      stubModel(t);
      const res = await fetch(`${url}/api/employees/bad-id`);
      assert.equal(res.status, 400);
      assert.deepEqual(await res.json(), { success: false, message: 'Invalid employee ID format' });
    });

    it('returns 400 for an operator object passed as the id', async (t) => {
      stubModel(t);
      const res = await fetch(`${url}/api/employees/${encodeURIComponent('{"$ne":1}')}`);
      assert.equal(res.status, 400);
      assert.equal((await res.json()).message, 'Invalid employee ID format');
    });

    it('returns 404 when the employee does not exist', async (t) => {
      stubModel(t);
      const res = await fetch(`${url}/api/employees/${MISSING_ID}`);
      assert.equal(res.status, 404);
      assert.deepEqual(await res.json(), { success: false, message: 'Employee not found' });
    });
  });

  describe('POST /api/employees', () => {
    it('creates an employee with trimmed, lowercased fields and returns 201', async (t) => {
      const calls = stubModel(t);
      const res = await postJson(`${url}/api/employees`, VALID_BODY);
      assert.equal(res.status, 201);
      const body = await res.json();
      assert.equal(body.success, true);
      assert.equal(body.message, 'Employee created successfully');
      assert.equal(body.data.email, 'jane@snsgroups.com');
      assert.equal(calls[0][0], 'create');
      assert.equal(calls[0][1].fullName, 'Jane Doe');
      assert.equal(calls[0][1].employeeId, 'EMP001');
      assert.equal(calls[0][1].email, 'jane@snsgroups.com');
    });

    it('drops fields that are not in the whitelist', async (t) => {
      const calls = stubModel(t);
      await postJson(`${url}/api/employees`, { ...VALID_BODY, role: 'admin', _id: 'x' });
      assert.equal(calls[0][1].role, undefined);
      assert.equal(calls[0][1]._id, undefined);
    });

    it('returns 409 with the duplicate field name', async (t) => {
      stubModel(t, { create: () => { throw dupError(); } });
      const res = await postJson(`${url}/api/employees`, VALID_BODY);
      assert.equal(res.status, 409);
      assert.deepEqual(await res.json(), { success: false, message: 'employeeId already exists' });
    });

    it('returns 400 with the joined messages for a Mongoose ValidationError', async (t) => {
      const err = new Error('validation failed');
      err.name = 'ValidationError';
      err.errors = { fullName: { message: 'Full name cannot exceed 100 characters' } };
      stubModel(t, { create: () => { throw err; } });
      const res = await postJson(`${url}/api/employees`, VALID_BODY);
      assert.equal(res.status, 400);
      assert.deepEqual(await res.json(), { success: false, message: 'Full name cannot exceed 100 characters' });
    });

    it('passes other database errors to the error handler (500)', async (t) => {
      stubModel(t, { create: () => { throw new Error('db down'); } });
      const res = await postJson(`${url}/api/employees`, VALID_BODY);
      assert.equal(res.status, 500);
      assert.deepEqual(await res.json(), { success: false, message: 'db down' });
    });
  });

  describe('PUT /api/employees/:id', () => {
    it('updates with validators on and returns the new document', async (t) => {
      const calls = stubModel(t);
      const res = await postJson(`${url}/api/employees/${ID}`, VALID_BODY, 'PUT');
      assert.equal(res.status, 200);
      const body = await res.json();
      assert.equal(body.message, 'Employee updated successfully');
      assert.equal(body.data.employeeId, 'EMP001');
      assert.deepEqual(calls[0].slice(0, 2), ['update', ID]);
      assert.deepEqual(calls[0][3], { new: true, runValidators: true });
    });

    it('returns 400 for an invalid id', async (t) => {
      stubModel(t);
      const res = await postJson(`${url}/api/employees/bad-id`, VALID_BODY, 'PUT');
      assert.equal(res.status, 400);
      assert.equal((await res.json()).message, 'Invalid employee ID format');
    });

    it('returns 404 when the employee does not exist', async (t) => {
      stubModel(t);
      const res = await postJson(`${url}/api/employees/${MISSING_ID}`, VALID_BODY, 'PUT');
      assert.equal(res.status, 404);
      assert.equal((await res.json()).message, 'Employee not found');
    });

    it('returns 409 on a duplicate', async (t) => {
      stubModel(t, { findByIdAndUpdate: () => { throw dupError(); } });
      const res = await postJson(`${url}/api/employees/${ID}`, VALID_BODY, 'PUT');
      assert.equal(res.status, 409);
      assert.equal((await res.json()).message, 'employeeId already exists');
    });
  });

  describe('DELETE /api/employees/:id', () => {
    it('deletes the employee', async (t) => {
      stubModel(t);
      const res = await fetch(`${url}/api/employees/${ID}`, { method: 'DELETE' });
      assert.equal(res.status, 200);
      assert.deepEqual(await res.json(), { success: true, message: 'Employee deleted successfully' });
    });

    it('returns 400 for an invalid id', async (t) => {
      stubModel(t);
      const res = await fetch(`${url}/api/employees/bad-id`, { method: 'DELETE' });
      assert.equal(res.status, 400);
      assert.equal((await res.json()).message, 'Invalid employee ID format');
    });

    it('returns 404 when the employee does not exist', async (t) => {
      stubModel(t);
      const res = await fetch(`${url}/api/employees/${MISSING_ID}`, { method: 'DELETE' });
      assert.equal(res.status, 404);
      assert.equal((await res.json()).message, 'Employee not found');
    });
  });

  describe('404 handler', () => {
    it('returns the JSON 404 for an unknown path', async (t) => {
      stubModel(t);
      const res = await fetch(`${url}/nope`);
      assert.equal(res.status, 404);
      assert.deepEqual(await res.json(), { success: false, message: 'Route not found' });
    });

    it('returns the JSON 404 for an unknown API path', async (t) => {
      stubModel(t);
      const res = await fetch(`${url}/api/nope`);
      assert.equal(res.status, 404);
      assert.equal((await res.json()).message, 'Route not found');
    });

    it('returns the JSON 404 for a method the item route does not support', async (t) => {
      stubModel(t);
      const res = await fetch(`${url}/api/employees/${ID}`, { method: 'PATCH' });
      assert.equal(res.status, 404);
      assert.equal((await res.json()).message, 'Route not found');
    });
  });
});
