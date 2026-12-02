import type { NextConfig } from "next";

const config: NextConfig = {
  reactStrictMode: true,
  // O Docker precisa do output standalone para a imagem de produção.
  output: "standalone",
  typescript: { ignoreBuildErrors: false },
  eslint: { ignoreDuringBuilds: true },
};

export default config;
