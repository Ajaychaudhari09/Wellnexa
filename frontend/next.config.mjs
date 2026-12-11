// Dedicated classroom preview. There is no production API origin or mail bridge in this build.
export default {
  reactStrictMode: true,
  env: {
    NEXT_PUBLIC_WELLNEXA_SAME_ORIGIN_AUTH: '0',
    NEXT_PUBLIC_WELLNEXA_HOSTED: '0',
    NEXT_PUBLIC_WELLNEXA_COLLEGE_DEMO: '1',
    NEXT_PUBLIC_API_URL: '',
  },
  agentRules: false,
  experimental: {agentUpgrade: false},
  images: {unoptimized: true},
};
