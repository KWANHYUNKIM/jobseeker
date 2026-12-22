import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './styles/global.css'
import App from './app/App.tsx'
import { migrateLegacyHash } from './utils/navigation'
import { trackVisit } from './utils/track'

// 예전 해시 주소(#radar/netflix)로 저장된 북마크·공유 링크를 새 경로로 넘긴 뒤 그린다.
// 렌더 전에 해야 첫 화면이 옛 주소로 한 번 그려졌다가 튀는 일이 없다.
migrateLegacyHash()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)

// 개발 중 데이터 파일(공고·마인드맵)이 바뀌면 새로 읽는다(vite.config 의 data-reload). 채용 지도는 API 로 읽고,
// 새로고침하면 보던 자리·고른 회사를 잃어 전국으로 튕기므로 건너뛴다 — 크롤러가 돌 때마다 화면이 리셋되던 것
if (import.meta.hot) import.meta.hot.on('data-reload', () => { if (!location.pathname.startsWith('/job-map')) location.reload() })

// 방문 시작 1회. 화면이 그려지기 전에 불러도 되지만, 렌더 실패로 화면이
// 안 뜬 방문까지 '들어왔다'로 세지 않도록 마운트 뒤에 둔다.
trackVisit()
