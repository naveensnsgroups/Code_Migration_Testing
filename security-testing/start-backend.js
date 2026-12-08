// Test harness: runs the REAL backend/server.js (express, helmet, cors, rate-limit,
// mongo-sanitize, zod validation, controllers, error handler) but replaces only the
// MongoDB connection and the Employee model with an in-memory store, because the
// sandbox cannot reach MongoDB Atlas or download a mongod binary.
const path = require('path');
const BACKEND = '/home/user/project/backend';
const req = (p) => require(path.join(BACKEND, 'node_modules', p));
const mongoose = req('mongoose');

// 1) Replace the DB connector (no-op: the in-memory store needs no connection)
const dbPath = path.join(BACKEND, 'config/db.js');
require.cache[dbPath] = { id: dbPath, filename: dbPath, loaded: true,
  exports: async () => console.log('[harness] in-memory store (no MongoDB connection)') };

// 2) Replace the Employee model with an in-memory, mongoose-like store
const store = new Map();
const docs = () => [...store.values()];
const clone = (d) => JSON.parse(JSON.stringify(d));
const uniqueCheck = (candidate, selfId) => {
  for (const f of ['employeeId', 'email']) {
    const dup = docs().find((d) => d[f] === candidate[f] && String(d._id) !== String(selfId));
    if (dup) {
      const e = new Error(`E11000 duplicate key error collection: HR index: ${f}_1 dup key`);
      e.code = 11000; e.keyValue = { [f]: candidate[f] }; throw e;
    }
  }
};
const castDate = (field, v) => {
  if (v === undefined || v === null || v === '') return undefined;
  const d = new Date(v);
  if (Number.isNaN(d.getTime())) {
    const e = new Error(`Cast to date failed for value "${v}" (type string) at path "${field}" because of "CastError"`);
    e.name = 'CastError'; throw e;
  }
  return d;
};
const hydrate = (data) => {
  const out = { ...data };
  out._id = data._id || new mongoose.Types.ObjectId();
  out.createdAt = data.createdAt || new Date();
  out.updatedAt = new Date();
  out.__v = 0;
  for (const f of ['dateOfBirth', 'joinDate']) out[f] = castDate(f, data[f]);
  return out;
};
const toOut = (d) => clone(d);
const Employee = {
  find() {
    let list = docs();
    const q = {
      sort() { list = list.sort((a, b) => b.createdAt - a.createdAt); return q; },
      skip(n) { list = list.slice(n); return q; },
      limit(n) { list = n < 0 ? list.slice(0, -n) : list.slice(0, n); return q; },
      then(res, rej) { return Promise.resolve(list.map(toOut)).then(res, rej); },
    };
    return q;
  },
  countDocuments: async () => store.size,
  async create(data) {
    const doc = hydrate(data);
    uniqueCheck(doc, doc._id);
    store.set(String(doc._id), doc);
    return toOut(doc);
  },
  async findById(id) { const d = store.get(String(id)); return d ? toOut(d) : null; },
  async findByIdAndUpdate(id, patch) {
    const cur = store.get(String(id));
    if (!cur) return null;
    const next = { ...cur, ...hydrate({ ...cur, ...patch }), _id: cur._id, createdAt: cur.createdAt };
    uniqueCheck(next, next._id);
    store.set(String(id), next);
    return toOut(next);
  },
  async findByIdAndDelete(id) {
    const cur = store.get(String(id));
    if (!cur) return null;
    store.delete(String(id));
    return toOut(cur);
  },
};
// Seed with SYNTHETIC sample records (no real personal data)
const seed = [
  { fullName: 'Test Employee One', employeeId: 'EMP001', email: 'test.one@snsgroups.com', phone: '9000000001',
    dateOfBirth: '1990-01-15', gender: 'Male', address: '1 Sample Street, Testville', department: 'IT',
    position: 'Engineer', joinDate: '2022-03-01' },
  { fullName: 'Test Employee Two', employeeId: 'EMP002', email: 'test.two@snsgroups.com', phone: '9000000002',
    dateOfBirth: '1992-07-20', gender: 'Female', address: '2 Sample Avenue, Testville', department: 'HR',
    position: 'Recruiter', joinDate: '2023-06-10' },
];
seed.forEach((s) => { const d = hydrate(s); store.set(String(d._id), d); });

const modelPath = path.join(BACKEND, 'models/Employee.js');
require.cache[modelPath] = { id: modelPath, filename: modelPath, loaded: true, exports: Employee };

// 3) Run the real server
require(path.join(BACKEND, 'server.js'));
