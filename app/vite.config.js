import { defineConfig } from 'vite';
import { svelte } from '@sveltejs/vite-plugin-svelte';
import { VitePWA } from 'vite-plugin-pwa';

export default defineConfig({
  base: './',
  plugins: [
    svelte(),
    VitePWA({
      registerType: 'autoUpdate',
      includeManifestIcons: false,
      injectRegister: 'script-defer',
      manifest: {
        name: 'Тести ПДР України',
        short_name: 'Тести ПДР',
        description: 'Підготовка до теоретичного іспиту з ПДР: іспит, теми, помилки, текст правил. Працює офлайн.',
        lang: 'uk',
        start_url: './',
        scope: './',
        display: 'standalone',
        orientation: 'portrait',
        background_color: '#ffffff',
        theme_color: '#c62828',
        icons: [
          { src: 'icon-192.png', sizes: '192x192', type: 'image/png' },
          { src: 'icon-512.png', sizes: '512x512', type: 'image/png' },
          { src: 'icon-maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
          { src: 'icon.svg', sizes: 'any', type: 'image/svg+xml' },
        ],
      },
      workbox: {
        // App shell + the two data files. Images (≈21 MB) are cached on demand instead.
        globPatterns: ['*.{html,js,css,svg,png,ico}', 'assets/**/*.{js,css,svg,png,woff2}', 'data/*.json'],
        globIgnores: ['data/img/**', 'data/rules-img/**'],
        maximumFileSizeToCacheInBytes: 15 * 1024 * 1024,
        navigateFallback: 'index.html',
        cleanupOutdatedCaches: true,
        runtimeCaching: [
          {
            urlPattern: ({ url }) => /\/data\/(img|rules-img)\//.test(url.pathname),
            handler: 'CacheFirst',
            options: {
              cacheName: 'pdr-images',
              expiration: { maxEntries: 4000, purgeOnQuotaError: true },
              cacheableResponse: { statuses: [0, 200] },
            },
          },
        ],
      },
    }),
  ],
  build: { target: 'es2020', chunkSizeWarningLimit: 300 },
});
