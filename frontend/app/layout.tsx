import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { SessionProvider } from "@/components/session";
import { Shell } from "@/components/shell";
import { ToastProvider } from "@/components/toast";
import "./globals.css";

export const metadata: Metadata = {
  title: "Twiggy Genie",
  description: "Order food by chatting. Genie respects your diet, allergies and budget.",
};
export const viewport: Viewport = { themeColor: "#17603c" };

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en-IN">
      <body>
        <ToastProvider>
          <SessionProvider>
            <Shell>{children}</Shell>
          </SessionProvider>
        </ToastProvider>
      </body>
    </html>
  );
}
