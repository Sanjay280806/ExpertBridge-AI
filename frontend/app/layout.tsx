import type { Metadata } from "next";

import { Toaster } from "@/components/ui/sonner";

import "./globals.css";
import { Providers } from "./providers";

export const metadata: Metadata = {
  title: { default: "ExpertBridge AI", template: "%s · ExpertBridge AI" },
  description:
    "Ask the AI about company knowledge, and a senior colleague when that is not enough.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body className="min-h-dvh">
        <Providers>{children}</Providers>
        <Toaster position="bottom-right" />
      </body>
    </html>
  );
}
