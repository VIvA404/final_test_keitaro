import vue from '@vitejs/plugin-vue'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
  const { API_PROXY_TARGET = 'http://127.0.0.1:8000' } = loadEnv(mode, process.cwd(), 'API_')
  const proxy = { '/api': API_PROXY_TARGET }

  return {
    plugins: [vue()],
    server: { proxy },
    preview: { proxy },
  }
})
