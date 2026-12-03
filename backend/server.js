const dotenv     = require('dotenv');
const connectDB  = require('./config/db');

// Load env vars before anything else (the app reads CLIENT_URL when it is built)
dotenv.config();

// Connect to MongoDB Atlas
connectDB();

const app = require('./app');

// ─── Start Server ─────────────────────────────────────────────────────────────
const PORT = process.env.PORT || 5000;
app.listen(PORT, (error) => {
  if (error) {
    console.error(`Server failed to start on port ${PORT}:`, error.message);
    process.exit(1);
  }
  console.log(`Server running in ${process.env.NODE_ENV || 'development'} mode on port ${PORT}`);
});
