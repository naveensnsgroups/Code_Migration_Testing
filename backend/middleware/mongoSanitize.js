// Replacement for express-mongo-sanitize@2 (default options).
//
// express-mongo-sanitize assigns `req[key] = …` for `query`, and Express 5 makes
// `req.query` a getter without a setter, so the original middleware throws on
// every request. This keeps the same rules: remove every key that starts with "$"
// or contains ".", recursively, from body, params, headers and query.

const PROHIBITED_KEY = /^\$|\./;

const stripProhibitedKeys = (target) => {
  (function walk(obj) {
    if (Array.isArray(obj)) return obj.forEach(walk);
    if (typeof obj !== 'object' || obj === null) return;

    Object.keys(obj).forEach((key) => {
      if (PROHIBITED_KEY.test(key)) {
        delete obj[key];
        return;
      }
      walk(obj[key]);
    });
  })(target);
  return target;
};

const mongoSanitize = () => (req, res, next) => {
  if (req.body) stripProhibitedKeys(req.body);
  if (req.params) stripProhibitedKeys(req.params);
  if (req.headers) stripProhibitedKeys(req.headers);
  if (req.query) {
    // Express 5 builds req.query on each read, so store the cleaned copy on the request.
    const query = stripProhibitedKeys(req.query);
    Object.defineProperty(req, 'query', {
      value: query,
      writable: true,
      enumerable: true,
      configurable: true,
    });
  }
  next();
};

module.exports = mongoSanitize;
