import React from "react";
import "./globals.css";
import { SkipToContent } from "../components/ui/SkipToContent";
import { Navbar } from "../components/ui/Navbar";
import { Footer } from "../components/ui/Footer";

export const metadata = {
  title: "Kaivinai (கைவினை) — Traditional Craft Knowledge Platform",
  description:
    "AI-first preservation platform for Sikalnayakanpet Kalamkari, Thanjavur art, and Tamil Nadu craft traditions anchored in physical evidence and artisan intellectual sovereignty.",
  keywords: [
    "Kaivinai",
    "Tamil Nadu craft",
    "Kalamkari",
    "Thanjavur art",
    "cultural preservation",
    "artisan tacit knowledge",
    "evidence grounding",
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
