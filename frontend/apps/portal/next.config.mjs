const apiHost = process.env.ARDP_API_HOST === "0.0.0.0" ? "localhost" : process.env.ARDP_API_HOST;
const apiPort = process.env.ARDP_API_PORT;
// CI 는 앞 단계(`pnpm lint` · `pnpm typecheck`)에서 더 넓게 검사하므로 빌드 안의 같은 검사를 생략.
// Docker 이미지 빌드에는 `CI` 가 없어 그대로 검사.
const checkedBefore = process.env.CI === "true";

/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  reactStrictMode: true,
  eslint: { ignoreDuringBuilds: checkedBefore },
  typescript: { ignoreBuildErrors: checkedBefore },
  env: {
    NEXT_PUBLIC_API_HOST: apiHost,
    NEXT_PUBLIC_API_PORT: apiPort,
  },
  ...(apiHost ? { allowedDevOrigins: [apiHost] } : {}),
};

export default nextConfig;
