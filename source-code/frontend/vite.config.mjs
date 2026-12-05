import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  if (!env.VITE_API_TARGET) throw new Error('VITE_API_TARGET must be set in source-code/frontend/.env.local')
  if (!env.VITE_DEV_HOST || !env.VITE_DEV_PORT) throw new Error('VITE_DEV_HOST and VITE_DEV_PORT must be set in source-code/frontend/.env.local')
  return {
  server: {
    host: env.VITE_DEV_HOST,
    port: Number(env.VITE_DEV_PORT),
    strictPort: true,
    proxy: {
      '/api': {
        target: env.VITE_API_TARGET,
        changeOrigin: true
      }
    }
  }
  }
})
