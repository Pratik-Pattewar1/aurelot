import type { NextConfig } from "next";

// Allow next/image to optimise ONLY public objects from this project's Supabase Storage.
const supabaseHost = process.env.NEXT_PUBLIC_SUPABASE_URL
  ? new URL(process.env.NEXT_PUBLIC_SUPABASE_URL).hostname
  : undefined;

const nextConfig: NextConfig = {
  images: {
    remotePatterns: supabaseHost
      ? [{ protocol: "https", hostname: supabaseHost, pathname: "/storage/v1/object/public/**" }]
      : [],
    // Photos are stored under unique, never-reused names, so resized copies can be cached
    // for a day instead of following Storage's 5-minute header (which forced re-optimising).
    minimumCacheTTL: 86_400,
    // Responsive widths actually used by cards (≈270–640px), the detail gallery (≈700px) and phones.
    deviceSizes: [640, 750, 828, 1080, 1200, 1600],
    imageSizes: [64, 96, 128, 256, 384],
  },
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
