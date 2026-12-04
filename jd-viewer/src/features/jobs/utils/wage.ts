import { useEffect, useState } from 'react'
import { apiGet } from '../../../api/client'
import type { CompanySize } from '../../../types'

// 연차별 시장 시세 — 고용노동부 고용형태별노동실태조사(KOSIS)를 crawl_company_facts `wage` 가 DB market_wage·market_wage_size 에 쓰고,
// 뷰어 API `/api/market-wage` 가 준다(정적 파일 없음 — API 가 안 되면 시세·추정치를 그리지 않는다).
// 공고 상세의 '연차별 시세'(MarketWage)와 잡 리스트의 '연봉 추정'이 같은 계산을 쓴다 — 두 화면의 숫자가 갈리면 안 된다.

export interface WageDoc {
  year: string
  source: { title: string; url: string }
  note: string
  occupations: Record<string, { name: string; careers: Record<string, { annual_만원?: number; workers?: number }> }>
  sizes_college: Record<string, Record<string, { annual_만원?: number; tenure_years?: number }>>
}

let wagePromise: Promise<WageDoc | null> | null = null
export function loadWage(): Promise<WageDoc | null> {
  if (!wagePromise) {
    wagePromise = apiGet<WageDoc>('/api/market-wage').catch(() => null)
  }
  return wagePromise
}

/** 시세 문서 하나를 화면 전체가 나눠 쓴다(요청은 한 번). 못 받으면 null. */
export function useWage(): WageDoc | null {
  const [doc, setDoc] = useState<WageDoc | null>(null)
  useEffect(() => {
    let alive = true
    loadWage().then((d) => alive && setDoc(d))
    return () => {
      alive = false
    }
  }, [])
  return doc
}

/** 공고 제목 → 한국표준직업분류 직종. 모르면 소프트웨어 전문가(222). */
export function occupationOf(title: string): string {
  const t = title.toLowerCase()
  // ux·bx 는 낱말일 때만 — 'linux' 안의 ux 가 디자이너로 잡히던 것
  if (/디자이너|designer|ui\/?ux|\bux\b|ui 디자인|\bbx\b|그래픽/.test(t)) return '28'
  if (/회로|fpga|asic|반도체|하드웨어 엔지니어|hw 엔지니어|pcb|아날로그|rf /.test(t)) return '234'
  if (/로봇|기계|메카|mechanical/.test(t)) return '235'
  if (/데이터|data|ml|머신러닝|딥러닝|ai |ai$|인공지능|llm|dba|database|네트워크|network|보안|security|인프라|infra|devops|sre|클라우드|cloud/.test(t)) return '223'
  if (/웹마스터|운영자|웹 운영|사이트 운영|전산 운영|헬프데스크/.test(t)) return '224'
  return '222'
}

export const SIZE_KEYS: [number, string][] = [
  [9, '5~9인'],
  [29, '10~29인'],
  [99, '30~99인'],
  [299, '100~299인'],
  [499, '300~499인'],
  [Infinity, '500인이상'],
]
export function sizeOf(employees?: number | null): string | null {
  if (!employees || employees < 5) return null
  return SIZE_KEYS.find(([max]) => employees <= max)![1]
}

export const CAREERS: [string, string][] = [
  ['1년미만', '1년 미만(신입)'],
  ['1~3년미만', '1~3년'],
  ['3~5년미만', '3~5년'],
  ['5~10년미만', '5~10년'],
  ['10년이상', '10년 이상'],
]

/** 경력 n년 → 통계의 경력 구간. */
function bandOf(years: number): string {
  if (years < 1) return '1년미만'
  if (years < 3) return '1~3년미만'
  if (years < 5) return '3~5년미만'
  if (years < 10) return '5~10년미만'
  return '10년이상'
}

/**
 * 공고의 경력 문구 → 시세를 볼 경력 구간과 화면 문구.
 * '신입·경력 3년' 처럼 둘 다 받으면 아래쪽(신입)을 기준으로 한다 — 가장 낮은 연차로 들어가는 사람의 값이 추정의 바닥이다.
 * 숫자는 문구에서 직접 읽는다(DB career_min 은 '경력 3~10년' 을 10 으로 넣는 경우가 있다).
 */
export interface CareerBand {
  key: string // 통계의 경력 구간
  label: string // 설명(툴팁) — '경력 무관 · 신입 기준'
  short: string // 목록 한 칸에 들어가는 말 — '신입 기준' · '3년차 기준'
}

export function careerBandOf(career: string | null | undefined, title = ''): CareerBand | null {
  const t = (career ?? '').trim()
  const NEW: CareerBand = { key: '1년미만', label: '신입 기준', short: '신입 기준' }
  // 인턴 급여는 통계에 없다 — 정규직으로 전환됐을 때의 신입 값이라고 적는다.
  if (/인턴|\bintern(ship)?\b/i.test(title)) return { key: '1년미만', label: '인턴 · 전환 시 신입 기준', short: '전환 시 신입' }
  if (/신입/.test(t)) return NEW
  // 경력 칸이 비었거나 '무관'·'경력'뿐이면 제목의 직급 낱말을 본다 — 'Senior …' 공고를 신입 값으로 보이지 않게.
  const vague = !t || /무관/.test(t) || !/\d/.test(t)
  if (vague) {
    const ti = title.toLowerCase()
    if (/\b(senior|sr\.?|staff|principal|lead|head)\b|시니어|책임|수석|팀장|리드/.test(ti))
      return { key: '5~10년미만', label: '시니어(제목) · 5~10년 기준', short: '시니어 기준' }
    if (/\b(junior|jr\.?)\b|주니어/.test(ti)) return { key: '1~3년미만', label: '주니어(제목) · 1~3년 기준', short: '주니어 기준' }
    if (/신입/.test(ti)) return NEW
  }
  if (!t || /무관/.test(t)) return { key: '1년미만', label: '경력 무관 · 신입 기준', short: '신입 기준' }
  // 첫 숫자 — '경력 3~10년' 은 3(범위의 아래쪽). '년' 앞 숫자를 찾으면 10 을 집는다.
  const m = t.match(/(\d+)/)
  if (m) {
    const n = parseInt(m[1], 10)
    if (n === 0) return NEW
    return { key: bandOf(n), label: `경력 ${n}년 기준`, short: `${n}년차 기준` }
  }
  if (/경력/.test(t)) return { key: '1~3년미만', label: '경력(연차 미표기) · 1~3년 기준', short: '1~3년 기준' }
  return null
}

/** 회사 규모 칩 → 통계의 규모 구간. 중소기업은 5~299인이 한데 섞여 있어 보정하지 않는다. */
const SIZE_OF_BUCKET: Partial<Record<CompanySize, string>> = { 대기업: '500인이상', 중견기업: '300~499인' }

/** 같은 나이대 전체에서 '이 규모 ÷ 전 규모' 비율 — 직종 값에 곱하는 규모 보정(두 통계를 이은 계산값). */
export function sizeRatio(doc: WageDoc, size: string | null): number | null {
  const all = doc.sizes_college['전규모5인이상']?.['전체']?.annual_만원
  const mine = size ? doc.sizes_college[size]?.['전체']?.annual_만원 : null
  return all && mine ? mine / all : null
}

export interface WageEstimate {
  annual: number // 만원, 10만원 단위로 반올림
  careerLabel: string // '신입 기준' · '경력 3년 기준' …
  careerShort: string // 목록용 짧은 말 — '3년차 기준'
  sizeLabel: string | null // 규모 보정을 했으면 그 구간('500인이상')
  occName: string
  year: string
}

/** 잡 리스트 한 줄의 연봉 추정 — 직종(제목) × 경력 구간(경력 문구) 전국 값, 대기업·중견이면 규모 보정. */
export function estimateWage(
  doc: WageDoc,
  job: { title?: string | null; career?: string | null; company_size?: CompanySize; overseas?: boolean },
): WageEstimate | null {
  // 해외 공고에 국내 통계를 붙이지 않는다.
  if (job.overseas) return null
  const band = careerBandOf(job.career, job.title || '')
  if (!band) return null
  const occ = doc.occupations[occupationOf(job.title || '')] ?? doc.occupations['222']
  const base = occ?.careers[band.key]?.annual_만원
  if (!occ || !base) return null
  const size = job.company_size ? (SIZE_OF_BUCKET[job.company_size] ?? null) : null
  const ratio = sizeRatio(doc, size)
  return {
    annual: Math.round((base * (ratio ?? 1)) / 10) * 10,
    careerLabel: band.label,
    careerShort: band.short,
    sizeLabel: ratio ? size : null,
    occName: occ.name,
    year: doc.year,
  }
}

export const man = (v?: number) =>
  v ? (v >= 10000 ? `${Math.floor(v / 10000)}억 ${(v % 10000).toLocaleString()}만원`.replace(' 0만원', '원') : `${v.toLocaleString()}만원`) : '–'
