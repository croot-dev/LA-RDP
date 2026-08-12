/** @type {import('next').NextConfig} */
// standalone: Dockerfile.web 이 .next/standalone 을 그대로 실행한다.
// 이 옵션이 없으면 런타임 이미지에 node_modules 전체를 넣어야 한다.
const nextConfig = { output: "standalone", reactStrictMode: true };
export default nextConfig;
