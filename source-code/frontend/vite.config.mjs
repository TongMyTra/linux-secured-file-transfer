import { defineConfig, loadEnv } from 'vite';

export default defineConfig(({ command, mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  if (command === 'serve' && !env.VITE_API_TARGET) throw new Error('VITE_API_TARGET must be set in source-code/frontend/.env.local');
  const port = env.VITE_DEV_PORT ? Number(env.VITE_DEV_PORT) : 5173;
  if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error('VITE_DEV_PORT must be a valid TCP port');
  const server = {
    host: env.VITE_DEV_HOST || '127.0.0.1',
    port,
    strictPort: true
  };
  if (env.VITE_API_TARGET) {
    server.proxy = {
      '/api': {
        target: env.VITE_API_TARGET,
        changeOrigin: true
      }
    };
  }
  return {
    server
  };
});
