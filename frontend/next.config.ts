import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // Self-contained server bundle for the production Docker image (DOCKER-D).
  output: "standalone",
};

export default nextConfig;
