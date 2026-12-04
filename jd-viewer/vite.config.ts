import { defineConfig, type PluginOption, type ViteDevServer } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import path from 'node:path'

// public/mindmap.md, public/all_jobs_enriched.json 변경 시 브라우저 자동 새로고침
function dataReloadPlugin(): PluginOption {
  const watched = [
    path.resolve(__dirname, 'public/mindmap.md'),
    path.resolve(__dirname, 'public/all_jobs_enriched.json'),
  ]
  return {
    name: 'data-reload',
    configureServer(server: ViteDevServer) {
      for (const f of watched) server.watcher.add(f)
      server.watcher.on('change', (file: string) => {
        if (watched.includes(file)) {
          server.ws.send({ type: 'full-reload', path: '*' })
          // eslint-disable-next-line no-console
          console.log(`[data-reload] ${path.basename(file)} 변경 감지 → 페이지 새로고침`)
        }
      })
    },
  }
}

export default defineConfig({
  plugins: [react(), tailwindcss(), dataReloadPlugin()],
  server: {
    // 회원 API 만은 같은 오리진으로 부른다(로그인 쿠키) — 운영은 nginx 가 /api/ 를 넘긴다.
    // Host 를 바꾸지 않는다(changeOrigin: false) — backend 가 Origin 과 Host 를 견준다(CSRF).
    // X-Real-IP 는 브라우저가 보낸 값을 버리고 실제 연결 주소로 덮는다(backend 는 127.0.0.1 에서 온 이 값을 믿는다).
    proxy: {
      '/api/account': {
        target: 'http://127.0.0.1:8771',
        changeOrigin: false,
        configure: (proxy) => {
          proxy.on('proxyReq', (proxyReq, req) => {
            proxyReq.setHeader('X-Real-IP', req.socket.remoteAddress ?? '')
            // 브라우저가 보낸 값은 버리고, 셸에 AUTH_PROXY_SECRET 이 있으면 그것만 붙인다(backend 의 같은 이름과 짝).
            proxyReq.removeHeader('X-Proxy-Secret')
            if (process.env.AUTH_PROXY_SECRET) proxyReq.setHeader('X-Proxy-Secret', process.env.AUTH_PROXY_SECRET)
          })
        },
      },
    },
    fs: {
      allow: [path.resolve(__dirname, '..')],
    },
  },
})
