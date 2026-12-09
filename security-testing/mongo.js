const { MongoMemoryServer } = require('mongodb-memory-server');
(async () => {
  const m = await MongoMemoryServer.create({ instance: { port: 27999, ip: '127.0.0.1', dbName: 'hr_local_test' } });
  console.log('LOCAL MONGO READY', m.getUri());
  setInterval(() => {}, 1 << 30);
})();
