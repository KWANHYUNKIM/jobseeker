import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
// 배포되는 global.css 를 그대로 읽는다 — '지금 사이트' 칸이 진짜와 같아야 비교가 된다. 이 파일은 고치지 않는다.
import '../../styles/global.css'
// 제안(A/B/C)은 [data-ix] 칸 안에서만 산다 — 지금 사이트에는 아무 영향이 없다.
import './intensity.css'
import { IxLab } from './IxLab'

// 개발 전용 실험실(ix-lab.html). vite build·프리렌더에 안 들어간다 — ix-lab.html 맨 위 설명.
createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <IxLab />
  </StrictMode>,
)
