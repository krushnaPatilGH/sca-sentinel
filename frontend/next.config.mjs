const backend = process.env.SENTINEL_API_URL || "http://127.0.0.1:8000";

export default {
  poweredByHeader: false,
  experimental: { proxyClientMaxBodySize: "18mb" },
  async rewrites() {
    return [
      { source: "/api/:path*", destination: backend + "/api/:path*" },
      { source: "/docs", destination: backend + "/docs" },
      { source: "/openapi.json", destination: backend + "/openapi.json" },
    ];
  },
};
