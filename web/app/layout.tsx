import type { Metadata, Viewport } from "next";
import { JetBrains_Mono, Space_Grotesk } from "next/font/google";
import { Toaster } from "@/components/ui/sonner";
import "./globals.css";

// NFR-01 rev 2: Space Grotesk for the interface, JetBrains Mono for numbers, timers and codes
const grotesk = Space_Grotesk({ variable: "--font-grotesk", subsets: ["latin"], weight: ["400", "500", "600", "700"] });
const mono = JetBrains_Mono({ variable: "--font-jetbrains", subsets: ["latin"], weight: ["400", "500", "600"] });

export const metadata: Metadata = {
  title: "GTM Lab · Tech Trek, Picanthon y Talo",
  description: "Simulador de go-to-market de Tech Trek, Picanthon y Talo",
};

export const viewport: Viewport = { themeColor: "#0d0d0d", colorScheme: "dark", viewportFit: "cover", interactiveWidget: "resizes-content" };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="es-AR" className={`${grotesk.variable} ${mono.variable} dark h-full`}>
      <body className="min-h-full antialiased">
        {children}
        {/* Under 600 px sonner uses mobileOffset: lift the stack above the home bar and sticky action bars (Lanzar) */}
        <Toaster
          position="bottom-right"
          theme="dark"
          expand
          visibleToasts={4}
          mobileOffset={{ bottom: "calc(5.5rem + env(safe-area-inset-bottom))", left: 16, right: 16 }}
        />
      </body>
    </html>
  );
}
