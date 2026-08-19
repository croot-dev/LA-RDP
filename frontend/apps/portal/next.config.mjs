import path from "node:path";
import { fileURLToPath } from "node:url";

/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  reactStrictMode: true,
  env: {
    NEXT_PUBLIC_API_HOST:
      process.env.ARDP_API_HOST === "0.0.0.0" ? "localhost" : process.env.ARDP_API_HOST,
    NEXT_PUBLIC_API_PORT: process.env.ARDP_API_PORT,
  },
};

export default nextConfig;
