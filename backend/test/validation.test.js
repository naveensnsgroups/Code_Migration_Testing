const { describe, it, before, after } = require('node:test');
const assert = require('node:assert/strict');
const { VALID_BODY, stubModel, startServer, stopServer, baseUrl, postJson } = require('./helpers');

describe('request validation (POST and PUT)', () => {
  let server;
  let url;

  before(async () => {
    server = await startServer();
    url = baseUrl(server);
  });
  after(() => stopServer(server));

  it('rejects invalid fields with every message and the per-field errors', async (t) => {
    const calls = stubModel(t);
    const res = await postJson(`${url}/api/employees`, {
      fullName: '', employeeId: 'X1', email: 'a@b.com', phone: '12',
    });
    assert.equal(res.status, 400);
    const body = await res.json();
    assert.equal(body.message, [
      'Full name is required',
      'Full name must contain only letters and spaces (no numbers or special characters)',
      'Employee ID must start with capital EMP followed by numbers (e.g. EMP001)',
      'Email must end with @snsgroups.com domain',
      'Phone number must be exactly 10 digits',
    ].join(', '));
    assert.deepEqual(body.errors.fullName._errors, [
      'Full name is required',
      'Full name must contain only letters and spaces (no numbers or special characters)',
    ]);
    assert.deepEqual(body.errors.phone._errors, ['Phone number must be exactly 10 digits']);
    assert.equal(calls.length, 0, 'invalid input must not reach the model');
  });

  it('reports the required-field messages when every field is missing', async (t) => {
    stubModel(t);
    const body = await (await postJson(`${url}/api/employees`, {})).json();
    assert.equal(body.message, 'Full name is required, Employee ID is required, Email is required, Phone number is required');
  });

  it('gives the same required-field messages when no body is sent', async (t) => {
    stubModel(t);
    const res = await fetch(`${url}/api/employees`, { method: 'POST' });
    assert.equal(res.status, 400);
    const body = await res.json();
    assert.equal(body.message, 'Full name is required, Employee ID is required, Email is required, Phone number is required');
  });

  it('gives the same required-field messages for a text/plain body', async (t) => {
    stubModel(t);
    const res = await fetch(`${url}/api/employees`, {
      method: 'POST',
      headers: { 'content-type': 'text/plain' },
      body: 'hello',
    });
    assert.equal(res.status, 400);
    assert.equal((await res.json()).message, 'Full name is required, Employee ID is required, Email is required, Phone number is required');
  });

  it('rejects a JSON array body', async (t) => {
    stubModel(t);
    const res = await postJson(`${url}/api/employees`, []);
    assert.equal(res.status, 400);
    assert.deepEqual(await res.json(), {
      success: false,
      message: 'Expected object, received array',
      errors: { _errors: ['Expected object, received array'] },
    });
  });

  it('rejects an operator object in a field', async (t) => {
    stubModel(t);
    const res = await postJson(`${url}/api/employees`, { ...VALID_BODY, fullName: { $ne: 'x' } });
    assert.equal(res.status, 400);
    assert.equal((await res.json()).message, 'Expected string, received object');
  });

  it('rejects a JSON null body with the body parser message', async (t) => {
    stubModel(t);
    const res = await fetch(`${url}/api/employees`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: 'null',
    });
    assert.equal(res.status, 400);
    assert.equal((await res.json()).message, 'Unexpected token \'n\', "null" is not valid JSON');
  });

  it('returns 400 with the body parser message for malformed JSON', async (t) => {
    stubModel(t);
    const res = await fetch(`${url}/api/employees`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: '{bad',
    });
    assert.equal(res.status, 400);
    assert.equal((await res.json()).message, 'Expected property name or \'}\' in JSON at position 1');
  });

  it('applies the same rules on PUT', async (t) => {
    stubModel(t);
    const res = await postJson(`${url}/api/employees/64b000000000000000000001`, { phone: '1' }, 'PUT');
    assert.equal(res.status, 400);
    assert.equal((await res.json()).message, 'Full name is required, Employee ID is required, Email is required, Phone number must be exactly 10 digits');
  });

  it('accepts a valid body and normalises it (trims, lowercases email)', async (t) => {
    const calls = stubModel(t);
    const res = await postJson(`${url}/api/employees`, VALID_BODY);
    assert.equal(res.status, 201);
    assert.equal(calls[0][1].email, 'jane@snsgroups.com');
    assert.equal(calls[0][1].employeeId, 'EMP001');
  });
});
