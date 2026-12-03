// NoSQL injection guard: removes keys that start with "$" or contain "." from
// req.body, req.params, req.headers and req.query (recursively), like
// express-mongo-sanitize 2.2.0 with its defaults.
//
// Replaces that package, which assigns req.query. Express 5 defines req.query as a
// getter only, so the package throws on every request.
const PROHIBITED_KEY = /^\$|\./;

const stripProhibitedKeys = (value) => {
  if (Array.isArray(value)) {
    value.forEach(stripProhibitedKeys);
  } else if (value !== null && typeof value === 'object') {
    for (const key of Object.keys(value)) {
      if (PROHIBITED_KEY.test(key)) {
        delete value[key];
      } else {
        stripProhibitedKeys(value[key]);
      }
    }
  }
  return value;
};

// Must run once, app-level and before the routes: it replaces req.query for the rest of the request.
const sanitize = (req, res, next) => {
  if (req.body) stripProhibitedKeys(req.body);
  if (req.params) stripProhibitedKeys(req.params);
  if (req.headers) stripProhibitedKeys(req.headers);
  if (req.query) {
    // Express 5 re-parses req.query on every access, so store the cleaned object on the request
    const query = stripProhibitedKeys(req.query);
    Object.defineProperty(req, 'query', { value: query, writable: true, configurable: true, enumerable: true });
  }
  next();
};

module.exports = sanitize;
