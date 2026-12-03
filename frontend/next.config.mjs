/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  agentRules: false,
  experimental: { agentUpgrade: false },
  images: {
    unoptimized: true,
  },
};

export default nextConfig;
