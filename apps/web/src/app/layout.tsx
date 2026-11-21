import type { Metadata } from "next";
import { JetBrains_Mono, Plus_Jakarta_Sans } from "next/font/google";
import "./globals.css";
import { OpsProvider } from "@/components/OpsProvider";

const jakarta = Plus_Jakarta_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-sans",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "OpsMate — Incident Investigation Console",
  description: "AI-powered application debugging, log correlation, runbook RAG, and MCP tools.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${jakarta.variable} ${jetbrainsMono.variable} dark`}>
      <body className="min-h-screen bg-[#070B09] text-[#EEF3F1] font-sans antialiased selection:bg-[#2CE5B5]/25 selection:text-[#7CFFD9]">
        <OpsProvider>{children}</OpsProvider>
      </body>
    </html>
  );
}
