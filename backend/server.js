const express    = require('express');
const cors       = require('cors');
const helmet     = require('helmet');
const rateLimit  = require('express-rate-limit');
const mongoSanitize = require('express-mongo-sanitize');
const dotenv     = require('dotenv');
const connectDB  = require('./config/db');
const swaggerUi  = require('swagger-ui-express');
const openApiSpec = require('./docs/openapi');

// Load env vars before anything else
dotenv.config();

// Connect to MongoDB Atlas
connectDB();

const app = express();

// Express 5 defaults to the 'simple' query parser; keep Express 4's 'extended' (qs) parser
app.set('query parser', 'extended');

// ─── Security Middleware ──────────────────────────────────────────────────────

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

// Express 5 makes req.query a getter-only property, which express-mongo-sanitize cannot
// reassign. Snapshot it as a plain property first (as Express 4 did) so it can be sanitised.
app.use((req, res, next) => {
  Object.defineProperty(req, 'query', { value: req.query, writable: true, enumerable: true, configurable: true });
  next();
});

// Prevent NoSQL injection (strips $ and . from req.body, req.params, req.query)
app.use(mongoSanitize());

// ─── Body Parsing ─────────────────────────────────────────────────────────────
app.use(express.json({ limit: '10kb' })); // reject payloads over 10kb

// Express 5 leaves req.body undefined when no JSON body was sent; Express 4 gave {}
app.use((req, res, next) => {
  req.body = req.body || {};
  next();
});

// ─── Routes ──────────────────────────────────────────────────────────────────
app.use('/api/employees', require('./routes/employeeRoutes'));

// Health check
app.get('/', (req, res) => {
  res.json({ success: true, message: 'Personal Details API is running.' });
});

// ─── API Documentation ───────────────────────────────────────────────────────
// OpenAPI 3 JSON and Swagger UI
app.get('/api-docs.json', (req, res) => {
  res.json(openApiSpec);
});
app.use('/api-docs', swaggerUi.serve, swaggerUi.setup(openApiSpec));

// ─── 404 Handler ─────────────────────────────────────────────────────────────
app.use((req, res) => {
  res.status(404).json({ success: false, message: 'Route not found' });
});

// ─── Global Error Handler ────────────────────────────────────────────────────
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

// ─── Start Server ─────────────────────────────────────────────────────────────
const PORT = process.env.PORT || 5000;
app.listen(PORT, () => {
  console.log(`Server running in ${process.env.NODE_ENV || 'development'} mode on port ${PORT}`);
});
