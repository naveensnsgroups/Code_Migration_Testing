// Shared helpers for the backend tests. No database: model methods are stubbed per test.
const Employee = require('../models/Employee');
const app = require('../app');

const ID = '64b000000000000000000001';
const MISSING_ID = '000000000000000000000002';

const EMP = {
  _id: ID,
  fullName: 'Jane Doe',
  employeeId: 'EMP001',
  email: 'jane@snsgroups.com',
  phone: '1234567890',
  dateOfBirth: '1990-01-02T00:00:00.000Z',
  gender: 'Female',
  address: 'Somewhere',
  department: 'IT',
  position: 'Developer',
  joinDate: '2020-01-01T00:00:00.000Z',
  createdAt: '2024-01-01T00:00:00.000Z',
  updatedAt: '2024-01-01T00:00:00.000Z',
  __v: 0,
};

const VALID_BODY = {
  fullName: ' Jane Doe ',
  employeeId: ' EMP001 ',
  email: '  Jane@SNSGroups.com ',
  phone: '1234567890',
  department: 'IT',
  gender: 'Female',
  dateOfBirth: '1990-01-02',
  joinDate: '2020-01-01',
  address: 'Somewhere',
  position: 'Developer',
};

const dupError = () =>
  Object.assign(new Error('E11000 duplicate key'), { code: 11000, keyValue: { employeeId: 'EMP001' } });

// Replaces the model methods the controllers call. Calls are recorded in `calls`
// so tests can check what reached the model. Overrides replace the defaults per test.
const stubModel = (t, overrides = {}) => {
  const calls = [];
  const find = () => {
    const chain = {
      sort: (s) => { calls.push(['sort', s]); return chain; },
      skip: (n) => { calls.push(['skip', n]); return chain; },
      limit: (n) => { calls.push(['limit', n]); return Promise.resolve([EMP]); },
    };
    return chain;
  };
  const defaults = {
    find,
    countDocuments: () => 3,
    findById: (id) => (id === ID ? EMP : null),
    create: (data) => { calls.push(['create', data]); return { ...EMP, ...data }; },
    findByIdAndUpdate: (id, data, options) => {
      calls.push(['update', id, data, options]);
      return id === ID ? { ...EMP, ...data } : null;
    },
    findByIdAndDelete: (id) => (id === ID ? EMP : null),
  };
  for (const [name, impl] of Object.entries({ ...defaults, ...overrides })) {
    t.mock.method(Employee, name, impl);
  }
  return calls;
};

// Starts the app on a random port. Use in before(), and close with stopServer() in after().
const startServer = () =>
  new Promise((resolve) => {
    const server = app.listen(0, () => resolve(server));
  });

const stopServer = (server) =>
  new Promise((resolve) => {
    server.close(resolve);
    server.closeAllConnections();
  });

const baseUrl = (server) => `http://127.0.0.1:${server.address().port}`;

const postJson = (url, body, method = 'POST') =>
  fetch(url, {
    method,
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body),
  });

module.exports = {
  app,
  Employee,
  ID,
  MISSING_ID,
  EMP,
  VALID_BODY,
  dupError,
  stubModel,
  startServer,
  stopServer,
  baseUrl,
  postJson,
};
