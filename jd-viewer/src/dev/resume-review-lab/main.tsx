import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '../../styles/global.css'
import { ResumeTab } from '../../features/resume-review/components/ResumeTab'

// 개발 전용(resume-review-lab.html) — 로그인·서버 없이 이력서 탭만 지어낸 예시로 띄운다. vite build·프리렌더에 안 들어간다.
// 목(mock)은 주소에 ?mockReview=1 이 있어야 켜진다 — 없으면 붙여서 다시 연다(진짜 서버를 부르지 않게).
const q = new URLSearchParams(window.location.search)
if (q.get('mockReview') !== '1') {
  q.set('mockReview', '1')
  window.location.replace(`${window.location.pathname}?${q}`)
} else {
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      {/* MyView 의 Shell 과 같은 틀 — 흰 바탕 + jd-container. */}
      <main className="h-full overflow-y-auto bg-white">
        <div className="jd-container space-y-6 py-8">
          <p className="text-sm text-(--color-muted)">개발 전용 예시 화면 · 지어낸 자료 · 서버를 부르지 않아요</p>
          <ResumeTab />
        </div>
      </main>
    </StrictMode>,
  )
}
