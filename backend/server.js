const dotenv     = require('dotenv');

// Load env vars before anything else
dotenv.config();

const connectDB  = require('./config/db');
const createApp  = require('./app');

// Connect to MongoDB Atlas
connectDB();

const app = createApp();

// ─── Start Server ─────────────────────────────────────────────────────────────
const PORT = process.env.PORT || 5000;
app.listen(PORT, () => {
  console.log(`Server running in ${process.env.NODE_ENV || 'development'} mode on port ${PORT}`);
});
