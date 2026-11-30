import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { VitePWA } from "vite-plugin-pwa";

// Numer wersji dodatku z ha-addon/config.yaml (w obrazie Dockera plik leży w /ha-addon).
// Do aplikacji trafia sam numer, nie cały plik. node:fs przez zmienną: projekt nie ma typów Node.
const nodeFs = "node:fs";
const { existsSync, readFileSync } = await import(nodeFs);
const configFile = new URL("../ha-addon/config.yaml", import.meta.url);
// Brak pliku albo numeru przerywa budowanie - inaczej napis w Ustawieniach zniknąłby po cichu
if (!existsSync(configFile)) throw new Error(`Brak ${configFile.pathname} - numer wersji do Ustawień`);
const appVersion: string = /^version:\s*"([^"]+)"/m.exec(readFileSync(configFile, "utf-8"))?.[1] ?? "";
if (!appVersion) throw new Error("Brak linii version: \"X.Y.Z\" w ha-addon/config.yaml");

export default defineConfig({
  define: { __APP_VERSION__: JSON.stringify(appVersion) },
  plugins: [
    react(),
    // PWA: manifest (ikona, nazwa na ekranie głównym) + service worker (szybsze ładowanie)
    VitePWA({
      registerType: "autoUpdate",
      includeAssets: ["apple-touch-icon.png"],
      manifest: {
        name: "Smocza strawa",
        short_name: "Smocza strawa",
        description: "Moje przepisy",
        lang: "pl",
        start_url: "/",
        display: "standalone",
        background_color: "#fffaf5",
        theme_color: "#e8692c",
        icons: [
          { src: "icon-192.png", sizes: "192x192", type: "image/png" },
          { src: "icon-512.png", sizes: "512x512", type: "image/png" },
          { src: "icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
        ],
        // Android: aplikacja pojawia się w menu "Udostępnij" (iPhone tego nie obsługuje)
        share_target: {
          action: "/dodaj",
          method: "GET",
          params: { title: "title", text: "text", url: "url" },
        },
      },
      workbox: {
        // Adresy API i obrazków zawsze idą do serwera, nie do index.html
        navigateFallbackDenylist: [/^\/api/, /^\/media/, /^\/docs/],
        runtimeCaching: [
          {
            urlPattern: ({ url }) => url.pathname.startsWith("/media/"),
            handler: "CacheFirst",
            options: { cacheName: "obrazki", expiration: { maxEntries: 500 } },
          },
        ],
      },
    }),
  ],
  server: {
    // W trybie deweloperskim (npm run dev) zapytania do API idą do backendu na porcie 8000
    proxy: {
      "/api": "http://localhost:8000",
      "/media": "http://localhost:8000",
    },
  },
});
