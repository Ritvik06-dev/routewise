import type { MetadataRoute } from "next";

/**
 * Web app manifest: makes RouteWise installable ("Add to Home Screen").
 * Installing also needs the site served over HTTPS (true once deployed).
 */
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "RouteWise - Custom Safety Engine",
    short_name: "RouteWise",
    description:
      "Describe what safety means to you and compare the fastest and safest routes across Bangalore.",
    start_url: "/",
    scope: "/",
    display: "standalone",
    background_color: "#0A0B0E",
    theme_color: "#0F1115",
    categories: ["navigation", "travel", "utilities"],
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/icons/maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
