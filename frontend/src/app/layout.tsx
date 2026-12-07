import type { Metadata, Viewport } from "next";
import { IBM_Plex_Mono, Instrument_Sans, Libre_Caslon_Display } from "next/font/google";

import { Providers } from "@/components/providers";
import "./globals.css";

// AURELOT type system (Figma 02): Libre Caslon Display for headings, Instrument Sans for the
// interface, IBM Plex Mono for receipts, verification data and eyebrow labels. The wordmark
// (Bodoni Moda) ships as outlined vector paths inside the logo, so it needs no web font.
const sans = Instrument_Sans({ variable: "--font-instrument", subsets: ["latin"] });
const mono = IBM_Plex_Mono({ variable: "--font-plex-mono", subsets: ["latin"], weight: ["400", "500"] });
const display = Libre_Caslon_Display({ variable: "--font-caslon", subsets: ["latin"], weight: "400" });

export const metadata: Metadata = {
  title: { default: "AURELOT · Sealed-bid auctions you can verify", template: "%s · AURELOT" },
  description:
    "Browse objects, place a private sealed offer and keep a receipt you can verify when the auction closes.",
  applicationName: "AURELOT",
};

export const viewport: Viewport = { themeColor: "#E8E6E1" };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`${sans.variable} ${mono.variable} ${display.variable} h-full antialiased`}
    >
      <body className="flex min-h-full flex-col">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
