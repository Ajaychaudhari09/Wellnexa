// Only the small authentication API uses this same-origin bridge. Large report
// uploads and ordinary data requests keep their existing direct API path.
const hosted = process.env.VERCEL === '1';
const sameOriginAuth = hosted || process.env.WELLNEXA_SAME_ORIGIN_AUTH === '1';
let authUpstream;
if (sameOriginAuth) {
  const configured = process.env.NEXT_PUBLIC_API_URL || '';
  let parsed;
  try { parsed = new URL(configured); } catch {}
  const localHttp = !hosted && parsed?.protocol === 'http:' &&
    ['localhost', '127.0.0.1', '[::1]'].includes(parsed.hostname);
  if (!parsed || !(parsed.protocol === 'https:' || localHttp) || parsed.username || parsed.password ||
      parsed.pathname !== '/' || parsed.search || parsed.hash) {
    throw new Error('Set NEXT_PUBLIC_API_URL to the HTTPS API origin (not the frontend URL).');
  }
  authUpstream = parsed.origin;
}

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  env: {
    NEXT_PUBLIC_WELLNEXA_SAME_ORIGIN_AUTH: sameOriginAuth ? '1' : '0',
    NEXT_PUBLIC_WELLNEXA_HOSTED: hosted ? '1' : '0',
  },
  async rewrites() {
    return sameOriginAuth
      ? [{source: '/api/auth/:path*', destination: authUpstream + '/api/auth/:path*'}]
      : [];
  },
  agentRules: false,
  experimental: { agentUpgrade: false },
  images: {
    unoptimized: true,
  },
};

export default nextConfig;
