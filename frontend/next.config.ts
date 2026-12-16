import type { NextConfig } from "next";

// Address of the API as seen by this server. The browser only ever talks to this site, so the
// session cookie stays on one address and no other website can be given access.
const backend = process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  // Every page shows private data that the browser loads after sign-in, so there is nothing to
  // prerender on the server.
  cacheComponents: false,
  partialPrefetching: false,
  poweredByHeader: false,
  experimental: {
    // A local model can need more than the default 30 seconds. Must be longer than
    // LLM_TIMEOUT_SECONDS, so that the API can report the problem itself.
    proxyTimeout: 300_000,
    // Slightly more than the largest MAX_UPLOAD_SIZE_MB, so that the API can refuse a large file
    // itself. Beyond this limit Next.js cuts the request off, and the API would wait for the rest.
    proxyClientMaxBodySize: "25mb",
  },
  rewrites: async () => [{ source: "/api/:path*", destination: `${backend}/api/:path*` }],
  headers: async () => [
    {
      source: "/:path*",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "X-Frame-Options", value: "DENY" },
        { key: "Referrer-Policy", value: "same-origin" },
        {
          key: "Permissions-Policy",
          value: "camera=(), microphone=(), geolocation=()",
        },
        // Scripts are restricted in slice 6.11, together with the other deployment checks.
        {
          key: "Content-Security-Policy",
          value: "frame-ancestors 'none'; object-src 'none'; base-uri 'self'; form-action 'self'",
        },
      ],
    },
  ],
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
