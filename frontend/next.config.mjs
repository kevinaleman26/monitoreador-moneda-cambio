/** El frontend reenvía /api/* al backend (mismo origen → sin CORS y el SSE funciona).
 *  Nota: las rewrites se fijan al compilar; en Docker BACKEND_URL llega como build-arg. */
const backend = process.env.BACKEND_URL || "http://localhost:8000";

/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  compress: false, // evita que se bufferee el stream SSE
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
  },
  async headers() {
    return [
      {
        source: "/sw.js",
        headers: [
          { key: "Cache-Control", value: "no-cache, no-store, must-revalidate" },
          { key: "Service-Worker-Allowed", value: "/" },
        ],
      },
    ];
  },
};

export default nextConfig;
