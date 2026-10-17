const rawTarget = process.env.BACKEND_API_URL || process.env.NEXT_PUBLIC_API_URL || "";
const backendUrl = rawTarget.trim().replace(/\/+$/, "");
const hasValidBackendTarget = Boolean(
  backendUrl && (backendUrl.startsWith("https://") || backendUrl.startsWith("http://"))
);

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  env: {
    // Statically exposes whether a valid backend rewrite target was configured at build time
    NEXT_PUBLIC_HAS_BACKEND_REWRITE: hasValidBackendTarget ? "true" : "false",
  },
  async rewrites() {
    // Only configure rewrites when an absolute HTTP/HTTPS backend URL is specified
    if (!hasValidBackendTarget) {
      return [];
    }

    return [
      {
        source: "/health/:path*",
        destination: `${backendUrl}/health/:path*`,
      },
      {
        source: "/v1/:path*",
        destination: `${backendUrl}/v1/:path*`,
      },
    ];
  },
};

export default nextConfig;
