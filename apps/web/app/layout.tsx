import type { Metadata } from "next";
import { AppShell } from "@/components/AppShell";
import "./globals.css";

export const metadata: Metadata = {
  title: "SignalMap — Company outlook from public records",
  description: "Trace possible company activity back to the public records that support it.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en-AU">
      <body><AppShell>{children}</AppShell></body>
    </html>
  );
}
