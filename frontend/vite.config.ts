import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['icon.svg', 'apple-touch-icon.png'],
      // opening /api/... in a tab must reach the API, not the SPA's index.html fallback
      workbox: { navigateFallbackDenylist: [/^\/api\//] },
      manifest: {
        name: 'Delve',
        short_name: 'Delve',
        description: 'The Chanakya University research commons',
        start_url: '/',
        display: 'standalone',
        theme_color: '#0C0C0B',
        background_color: '#0C0C0B',
        icons: [
          { src: 'pwa-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
          { src: 'pwa-512.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
          { src: 'maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
          { src: 'icon.svg', sizes: 'any', type: 'image/svg+xml', purpose: 'any' },
        ],
      },
    }),
  ],
  server: {
    // API published on the host by docker compose (API_HOST_PORT)
    proxy: { '/api': { target: 'http://localhost:8010', changeOrigin: true } },
  },
})
