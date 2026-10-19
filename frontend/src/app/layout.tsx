import React from "react";
import "./globals.css";
import { SkipToContent } from "../components/ui/SkipToContent";
import { Navbar } from "../components/ui/Navbar";
import { Footer } from "../components/ui/Footer";

export const metadata = {
  title: "Kaivinai (கைவினை): Living Archive of Traditional Indian Crafts",
  description:
    "A living digital archive preserving traditional crafts through artisans' demonstrations. Explore techniques, watch master practitioners, and understand generations of craft knowledge.",
  icons: {
    icon: "/favicon.svg",
  },
  keywords: [
    "Kaivinai",
    "Tamil Nadu craft",
    "Kalamkari",
    "Thanjavur art",
    "Swamimalai bronze",
    "Kanchipuram silk",
    "traditional craft preservation",
    "artisan techniques",
    "living heritage",
  ],
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>
        <SkipToContent />
        <Navbar />
        <main id="main-content" className="main-content">
          {children}
        </main>
        <Footer />
      </body>
    </html>
  );
}
