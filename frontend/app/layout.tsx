import type { Metadata, Viewport } from "next";
import Nav from "@/components/Nav";
import SwRegister from "@/components/SwRegister";
import "./globals.css";

export const metadata: Metadata = {
  title: "Monitoreador de moneda de cambio",
  description: "Tasas de cambio extraídas del conversor de OANDA, con alertas por rango.",
  manifest: "/manifest.webmanifest",
  icons: {
    icon: "/icons/icon-192.png",
    apple: "/icons/apple-touch-icon.png",
  },
  appleWebApp: { capable: true, title: "Monitor FX", statusBarStyle: "black-translucent" },
};

export const viewport: Viewport = {
  themeColor: "#2563eb",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es">
      <body>
        <SwRegister />
        <Nav />
        <main className="container">{children}</main>
      </body>
    </html>
  );
}
