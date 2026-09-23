const apiHost = process.env.ARDP_API_HOST === "0.0.0.0" ? "localhost" : process.env.ARDP_API_HOST;
const apiPort = process.env.ARDP_API_PORT;

/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  reactStrictMode: true,
  env: {
    NEXT_PUBLIC_API_HOST: apiHost,
    NEXT_PUBLIC_API_PORT: apiPort,
  },
  ...(apiHost ? { allowedDevOrigins: [apiHost] } : {}),
};

export default nextConfig;
