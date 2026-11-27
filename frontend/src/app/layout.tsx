import type { Metadata } from "next";
import "./globals.css";
import { ToastProvider } from "@/components/ui";

export const metadata: Metadata = {
  title: { default: "Flyer Worldwide Express", template: "%s · Flyer Worldwide Express" },
  description: "International courier operations, tracking and customer portal",
  icons: { icon: "/logo.webp" },
  robots: { index: false, follow: false },
};

// Applies the saved theme before paint (no flash). Stored per browser only; no personal data.
const themeScript = `try{var t=localStorage.getItem('fw-theme');if(t==='dark'||(!t&&matchMedia('(prefers-color-scheme: dark)').matches))document.documentElement.classList.add('dark')}catch(e){}`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body>
        <ToastProvider>{children}</ToastProvider>
      </body>
    </html>
  );
}
