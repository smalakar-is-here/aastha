import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "Project AASTHA v0.2.0 — Campaign Verification & Escrow Portal",
  description:
    "AI-assisted monotonic conformal triage (MONCE-Tri), CW-ALG prescription verification, SNR-Gate Sybil defense, and Polygon PoS milestone escrow transparency.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="antialiased text-slate-900 bg-slate-100">{children}</body>
    </html>
  );
}
