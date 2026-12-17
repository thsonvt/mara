import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  experimental: {
    // CPU inference in EKS can outlast three minutes. Allow the 600s A2A call to finish.
    proxyTimeout: process.env.NEXT_PUBLIC_MARA_LOCAL === "eks" ? 630_000 : 180_000,
  },
  async rewrites() {
    const backendUrl = process.env.BACKEND_URL ?? "http://localhost:8080";
    return [
      {
        source: "/api/:path*",
        destination: `${backendUrl}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
