import { estimateBuildMin, priceOf, type HwData, type Part } from './hardware'

// 용도별 '이럴 때 이 급을 산다' — 아래 상세 표(HardwareWorkloads)와 조립 화면 오른쪽 성능 칸이 같이 쓴다.
// 급을 가르는 문턱(VRAM 8·12·16·24GB, 멀티 지수 40·70, 효과 점수 55·100)은 우리가 정한 구분이다.

/** 그래픽 메모리 급 — 로컬 AI 에서 '무엇을 올릴 수 있나'는 속도보다 이 값이 먼저 정한다 */
export const VRAM_TIERS: { min: number; label: string; why: string }[] = [
  { min: 24, label: '24GB 이상', why: '큰 모델을 통째로 — 외부로 못 내보내는 문서를 다루는 사내 챗봇·연구용' },
  { min: 16, label: '16GB', why: '로컬 AI 를 제대로 시작하는 기본값 — 코딩 도우미에 여유, 이미지·작은 모델 미세조정까지' },
  { min: 12, label: '12GB', why: '코딩 도우미 크기(14B)를 통째로 올리는 최소선 — 게임이 주고 AI 는 곁들이는 사람' },
  { min: 0, label: '8GB 이하', why: '게임이 먼저, AI 는 맛보기 — 작은 모델(8B)·이미지 생성까지' },
]
export const tierOfVram = (v: number) => VRAM_TIERS.find((t) => v >= t.min)!

/** 개발 용도별 CPU 급 — 멀티 지수(9950X = 100) 문턱. X3D 는 게임 겸용으로 따로 본다 */
export const DEV_TIERS: { key: string; label: string; why: string; pick: (p: Part) => boolean }[] = [
  { key: 'big', label: '대형 빌드 · 컴파일이 일인 사람', why: 'C++·게임 엔진·안드로이드 풀 빌드, 로컬에서 여러 서비스를 한꺼번에 — 기다리는 시간이 곧 돈이다', pick: (p) => (p.perf.multi ?? 0) >= 70 && !/X3D/.test(p.name) },
  { key: 'mid', label: '일반 백엔드 · 풀스택', why: 'IDE 두어 개 + 도커 몇 개. 풀 빌드는 가끔이고 대부분 증분 빌드다', pick: (p) => (p.perf.multi ?? 0) >= 40 && (p.perf.multi ?? 0) < 70 && !/X3D/.test(p.name) },
  { key: 'game', label: '게임도 같이 하는 개발자', why: 'X3D — 게임 지수가 가장 높고 빌드는 중간. 하나로 둘 다 할 때', pick: (p) => /X3D/.test(p.name) },
  { key: 'light', label: '웹 · 가벼운 개발 · 공부', why: '프론트엔드·스크립트·강의 실습. 풀 빌드가 드물어 6코어로 충분하다', pick: (p) => (p.perf.multi ?? 0) < 40 && !/X3D/.test(p.name) },
]

/** 영상 편집 급 — DaVinci Resolve 효과 점수(Puget 실측) 문턱 */
export const VIDEO_TIERS: { key: string; label: string; why: string; min: number }[] = [
  { key: 'pro', label: '편집이 본업 · 외주', why: '4K 멀티캠, 노이즈 제거·색보정 노드를 여러 겹 — 효과를 쌓아도 재생이 안 멈춘다', min: 100 },
  { key: 'mid', label: '4K 유튜브 · 브이로그', why: '컷 편집 + 가벼운 색보정·자막. 무거운 효과는 렌더 캐시를 걸고 본다', min: 55 },
  { key: 'entry', label: 'FHD 편집 · 컷 위주', why: '자르고 붙이고 자막. 4K 는 프록시(가벼운 사본)를 만들어 편집한다', min: 0 },
]

type Priced = { p: Part; price: number }

/** 오늘 가격이 있는 현행 부품만 */
function current(data: HwData, category: string): Priced[] {
  return data.parts
    .filter((p) => p.category === category && p.status === 'current')
    .map((p) => ({ p, price: priceOf(p, data.prices) }))
    .filter((x): x is Priced => x.price != null)
}

/** AI — VRAM 급마다 그 급의 카드(싼 순)와, 지금 카드보다 한 급 위에서 가장 싼 카드 */
export function aiTiers(data: HwData, gpu: Part) {
  const cards = current(data, 'gpu').map((x) => ({ ...x, vram: Number(x.p.specs.vram_gb) }))
  const tiers = [...VRAM_TIERS].reverse().map((t, i, all) => {
    const upper = all[i + 1]?.min ?? Infinity
    return { t, xs: cards.filter((c) => c.vram >= t.min && c.vram < upper).sort((a, c) => a.price - c.price) }
  })
  const my = tierOfVram(Number(gpu.specs.vram_gb))
  return { my, tiers, next: tiers.find((x) => x.t.min > my.min && x.xs.length) }
}

/** 개발 — 지금 CPU 의 빌드 시간과 급, 빌드가 20% 넘게 줄어드는 CPU 중 가장 싼 것 */
export function devTiers(data: HwData, cpu: Part) {
  const mins = estimateBuildMin(data.bench, cpu)
  const cpus = current(data, 'cpu').map((x) => ({ ...x, min: estimateBuildMin(data.bench, x.p) }))
  const step = cpus.filter((x) => x.min <= mins * 0.8).sort((a, c) => a.price - c.price)[0]
  return { mins, cpus, step, my: DEV_TIERS.find((t) => t.pick(cpu)) }
}

/** 영상 — 지금 카드의 실측 점수와 급, 효과 점수가 25% 넘게 오르는 카드 중 가장 싼 것 */
export function videoTiers(data: HwData, gpu: Part) {
  const vb = data.bench.video
  if (!vb) return null
  const s = vb.gpu[gpu.id]
  const cards = current(data, 'gpu')
    .filter((x) => vb.gpu[x.p.id])
    .map((x) => ({ ...x, v: vb.gpu[x.p.id] }))
  const step = s ? cards.filter((x) => x.v.effects >= s.effects * 1.25).sort((a, c) => a.price - c.price)[0] : undefined
  return { s, cards, step, my: s ? VIDEO_TIERS.find((t) => s.effects >= t.min) : undefined }
}
