import type { Metadata, Viewport } from "next";
import { Geist, JetBrains_Mono } from "next/font/google";
import { THEME_BOOT_SCRIPT } from "@/lib/theme";
import "./globals.css";

// Sans for street names, search and prose; mono for every numeric readout.
const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const jetbrainsMono = JetBrains_Mono({
  variable: "--font-jetbrains-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "RouteWise - your own definition of a safe route",
  description: "Compare the fastest and the safest route across Bangalore, scored by what safety means to you.",
  applicationName: "RouteWise",
  // iOS "Add to Home Screen": open full-screen like an app
  appleWebApp: { title: "RouteWise", statusBarStyle: "default" },
};

export const viewport: Viewport = {
  // useMapTheme rewrites these to match the chosen theme; these are the first-paint guesses
  themeColor: [
    { media: "(prefers-color-scheme: dark)", color: "#0F1115" },
    { media: "(prefers-color-scheme: light)", color: "#F4F6F9" },
  ],
  viewportFit: "cover", // draw under notches; the bottom sheet pads for the home indicator
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    // data-theme is set by the boot script before paint, so React must accept the DOM value
    <html
      lang="en"
      suppressHydrationWarning
      className={`${geistSans.variable} ${jetbrainsMono.variable} h-full antialiased`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOT_SCRIPT }} />
      </head>
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
