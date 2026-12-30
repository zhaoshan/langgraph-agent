import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const proxyTarget = env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8082'
  const devPort = Number(env.VITE_DEV_PORT || 5174)
  return {
    plugins: [react(), tailwindcss()],
    server: { port: devPort, proxy: { '/api': proxyTarget } },
  }
})
