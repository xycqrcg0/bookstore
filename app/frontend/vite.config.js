import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ command }) => ({
  plugins: [react()],
  // 构建产物由 Flask 挂在 /static/dist/ 下；dev server 从根路径提供，前端路由才能匹配 /
  base: command === 'build' ? '/static/dist/' : '/',
  build: { outDir: '../static/dist', emptyOutDir: true },
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:5000',
      '/static/style.css': 'http://127.0.0.1:5000',
    },
  },
}));
