const { PHASE_DEVELOPMENT_SERVER } = require('next/constants');
const apiOrigin = process.env.API_ORIGIN || 'http://127.0.0.1:8002';

/** @type {import('next').NextConfig} */
module.exports = (phase) => ({
  // Keep dev's hot-reload output separate from the production build directory.
  distDir: process.env.NEXT_DIST_DIR || (phase === PHASE_DEVELOPMENT_SERVER ? '.next-dev' : '.next'),
  async rewrites() {
    return [{ source: '/api/:path*', destination: `${apiOrigin}/api/:path*` }];
  },
});
