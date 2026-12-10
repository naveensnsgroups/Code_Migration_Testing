const express    = require('express');
const cors       = require('cors');
const helmet     = require('helmet');
const rateLimit  = require('express-rate-limit');
const swaggerUi  = require('swagger-ui-express');
const mongoSanitize = require('./middleware/mongoSanitize');
const employeeRoutes = require('./routes/employeeRoutes');
const openApiSpec = require('./docs/openapi');

const createApp = () => {
  const app = express();

  // Express 5 defaults to the "simple" query parser; keep the "extended" (qs) parser
  // so req.query is parsed exactly as in Express 4.
  app.set('query parser', 'extended');

  // ─── Security Middleware ────────────────────────────────────────────────────

  // Set secure HTTP headers
  app.use(helmet());

  // Restrict CORS to allowed frontend origin only (strips trailing slashes automatically)
  const allowedOrigins = (process.env.CLIENT_URL || 'http://localhost:5173')
    .split(',')
    .map((url) => url.trim().replace(/\/$/, ''));

  app.use(cors({
    origin: (origin, callback) => {
      // Allow requests with no origin (e.g. mobile apps, curl, Postman)
      if (!origin) return callback(null, true);

      const cleanOrigin = origin.replace(/\/$/, '');
      if (allowedOrigins.includes(cleanOrigin) || allowedOrigins.includes('*')) {
        callback(null, true);
      } else {
        callback(new Error('Not allowed by CORS'));
      }
    },
    methods: ['GET', 'POST', 'PUT', 'DELETE'],
    allowedHeaders: ['Content-Type'],
  }));

  // Rate limiting — max 100 requests per 15 minutes per IP
  const limiter = rateLimit({
    windowMs: 15 * 60 * 1000,
    max: 100,
    standardHeaders: true,
    legacyHeaders: false,
    message: { success: false, message: 'Too many requests, please try again later.' },
  });
  app.use('/api', limiter);

  // Prevent NoSQL injection (strips $ and . from req.body, req.params, req.query)
  app.use(mongoSanitize());

  // ─── Body Parsing ───────────────────────────────────────────────────────────
  app.use(express.json({ limit: '10kb' })); // reject payloads over 10kb

  // Express 5 leaves req.body undefined when no body was parsed (Express 4 used {}).
  // The validators expect an object, so keep the Express 4 behaviour.
  app.use((req, res, next) => {
    if (req.body === undefined) req.body = {};
    next();
  });

  // ─── Routes ────────────────────────────────────────────────────────────────
  app.use('/api/employees', employeeRoutes);

  // Health check
  app.get('/', (req, res) => {
    res.json({ success: true, message: 'Personal Details API is running.' });
  });

  // ─── API Documentation ─────────────────────────────────────────────────────
  app.get('/api-docs.json', (req, res) => {
    res.json(openApiSpec);
  });
  // validatorUrl: null stops Swagger UI sending the spec to the default online validator.
  app.use('/api-docs', swaggerUi.serve, swaggerUi.setup(openApiSpec, {
    swaggerOptions: { validatorUrl: null },
  }));

  // ─── 404 Handler ───────────────────────────────────────────────────────────
  app.use((req, res) => {
    res.status(404).json({ success: false, message: 'Route not found' });
  });

  // ─── Global Error Handler ──────────────────────────────────────────────────
  // Must have 4 parameters for Express to treat it as error middleware
  // eslint-disable-next-line no-unused-vars
  app.use((err, req, res, next) => {
    console.error(`[ERROR] ${req.method} ${req.originalUrl} —`, err.message);

    // Mongoose validation error
    if (err.name === 'ValidationError') {
      const messages = Object.values(err.errors).map((e) => e.message);
      return res.status(400).json({ success: false, message: messages.join(', ') });
    }

    // CORS error
    if (err.message === 'Not allowed by CORS') {
      return res.status(403).json({ success: false, message: 'CORS: Origin not allowed' });
    }

    const statusCode = err.statusCode || 500;
    const message =
      process.env.NODE_ENV === 'production' ? 'Internal Server Error' : err.message;

    res.status(statusCode).json({ success: false, message });
  });

  return app;
};

module.exports = createApp;
