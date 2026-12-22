// 채용 지도의 회사 점(/api/jobs/map) — 목록과 같은 조건의 공고 전부를 회사별로 묶은 것. 목록(20건씩)과 따로 받는다.
import { useEffect, useState } from 'react'
import { apiGet } from '../../api/client'
import type { Job } from '../../types'

export interface MapCompany {
  company: string; region: string | null; district: string | null; n: number
  jobs: [string, string][]; addr: string; basis: 'job' | 'company' | ''; pay: number | null
  /** 서버가 저장해 둔 [위도, 경도] — 없으면 화면이 addr 을 Geocoding 한다 */
  at: [number, number] | null
  /** 대기업·중견기업·중소기업 — 지도가 규모별로 색과 모양을 가른다(모르면 null) */
  size: string | null
}
interface MapResponse { total: number; truncated: boolean; companies: MapCompany[] }

export function useMapCompanies(qs: string) {
  const [state, setState] = useState<{ qs: string; data: MapResponse | null; error?: boolean }>({ qs: '', data: null })
  useEffect(() => {
    let alive = true
    apiGet<MapResponse>(`/api/jobs/map?${qs}`)
      .then(data => { if (alive) setState({ qs, data }) })
      .catch(() => { if (alive) setState({ qs, data: null, error: true }) })
    return () => { alive = false }
  }, [qs])
  return state.qs === qs ? { data: state.data, loading: false, error: !!state.error } : { data: null, loading: true, error: false }
}

/** 5,882(만원) → '평균 5,882만' */
export const payShort = (man: number | null) => man ? `평균 ${man.toLocaleString()}만` : ''

/** '(주)에이블랩스' · '에이블랩스(ABLE Labs Inc.)' → '에이블랩스' — 같은 회사를 하나로 */
export const companyKey = (s: string) => s.replace(/\(주\)|㈜|㈱|주식회사|\([^)]*\)/g, '').replace(/\s+/g, '').toLowerCase()

/** 회사 하나의 공고 전부 — 지도에서 회사를 누르면 패널에 펼친다(같은 지역·조건, 최대 200건) */
export function useCompanyJobs(company: string | null, baseQs: string) {
  const qs = company ? (() => { const p = new URLSearchParams(baseQs); p.set('q', company.replace(/\([^)]*\)/g, '').trim()); p.set('limit', '200'); p.set('page', '1'); return p.toString() })() : ''
  const [state, setState] = useState<{ qs: string; jobs: Job[] | null }>({ qs: '', jobs: null })
  useEffect(() => {
    if (!qs || !company) return
    let alive = true
    apiGet<{ items: Job[] }>(`/api/jobs?${qs}`)
      .then(d => { if (alive) setState({ qs, jobs: d.items.filter(j => companyKey(j.company) === companyKey(company)) }) })
      .catch(() => { if (alive) setState({ qs, jobs: [] }) })
    return () => { alive = false }
  }, [qs, company])
  return state.qs === qs ? state.jobs : null
}
