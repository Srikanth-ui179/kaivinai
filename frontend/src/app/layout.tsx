import React from "react";

export const metadata = {
  title: "Kaivinai — Traditional Craft Knowledge Platform",
  description: "AI-first preservation platform for Sikalnayakanpet Kalamkari and Thanjavur art traditions"
};

export default function RootLayout({
  children
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
