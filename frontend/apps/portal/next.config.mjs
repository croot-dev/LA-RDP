/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  reactStrictMode: true,
  env: {
    NEXT_PUBLIC_API_HOST:
      process.env.ARDP_API_HOST === "0.0.0.0" ? "localhost" : process.env.ARDP_API_HOST,
    NEXT_PUBLIC_API_PORT: process.env.ARDP_API_PORT,
  },
  // 브라우저가 커넥터를 직접 부르면 교차 출처라 CORS 에 막힌다. 같은 오리진으로 받아
  // 서버가 넘긴다. 주소는 `.env` 의 `ARDP_CONNECTOR_URL` 한 줄에서만 온다.
  async rewrites() {
    const connector = process.env.ARDP_CONNECTOR_URL;
    if (!connector) return [];
    return [
      {
        source: "/api/connector/:path*",
        destination: `${connector.replace(/\/$/, "")}/:path*`,
      },
    ];
  },
};

export default nextConfig;
