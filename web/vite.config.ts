import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import Components from 'unplugin-vue-components/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'
export default defineConfig({
  plugins: [
    vue(),
    Components({
      // Register only Element Plus controls actually rendered by each route.
      // Load the theme once, before the console's overrides, to preserve cascade order.
      dirs: [],
      dts: false,
      resolvers: [ElementPlusResolver({ importStyle: false, directives: false })],
    }),
  ],
  server: { proxy: { '/api': { target: 'http://127.0.0.1:3000', ws: true } } },
  build: { chunkSizeWarningLimit: 1200 },
})
