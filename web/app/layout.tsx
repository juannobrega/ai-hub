import type { Metadata, Viewport } from "next";
import "./globals.css";
import { THEME_BOOTSTRAP } from "@/lib/theme";
import { Providers } from "./providers";

export const metadata: Metadata = {
  title: { default: "AI Hub", template: "%s · AI Hub" },
  description: "Plataforma para criar, conectar, orquestrar e operar agentes de IA.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  colorScheme: "light dark",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="pt-BR" suppressHydrationWarning>
      <head>
        {/* Aplica o tema antes da primeira pintura. Sem isto, quem escolheu
            escuro vê um lampejo claro a cada carregamento. */}
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOTSTRAP }} />
      </head>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
