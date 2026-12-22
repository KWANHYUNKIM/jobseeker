import { defineConfig, type PluginOption, type ViteDevServer } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import path from 'node:path'

// public/mindmap.md, public/all_jobs_enriched.json 이 바뀌면 열린 화면에 알린다 — 새로고침할지는 main.tsx 가 화면마다 정한다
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
          // 강제 새로고침 대신 신호만 — 받는 쪽(main.tsx)이 채용 지도처럼 보던 자리를 잃으면 안 되는 화면에서는 새로고침하지 않는다
          server.ws.send({ type: 'custom', event: 'data-reload', data: { file: path.basename(file) } })
          console.log(`[data-reload] ${path.basename(file)} 변경 감지 → 열린 화면에 알림(채용 지도는 새로고침하지 않는다)`)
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
        target: process.env.CHECK_DEV_API === '1' ? 'http://127.0.0.1:8776' : 'http://127.0.0.1:8771',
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
