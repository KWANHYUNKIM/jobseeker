// 채용 지도의 회사 점(/api/jobs/map) — 목록과 같은 조건의 공고 전부를 회사별로 묶은 것. 목록(20건씩)과 따로 받는다.
import { useEffect, useState } from 'react'
import { apiGet } from '../../api/client'
import { toParams } from '../../features/jobs/api'
import { emptyFilter } from '../../features/jobs/utils/filter'
import type { Job } from '../../types'

export interface MapCompany {
  company: string; region: string | null; district: string | null; n: number
  /** 공고 키 최대 3개(제목은 싣지 않는다 — 회사를 누르면 useCompanyJobs 가 받는다) */
  jobs: string[]; addr: string; basis: 'job' | 'company' | ''; pay: number | null
  /** 서버가 저장해 둔 [위도, 경도] — 없으면 화면이 addr 을 Geocoding 한다 */
  at: [number, number] | null
  /** 대기업·중견기업·중소기업 — 지도가 규모별로 색과 모양을 가른다(모르면 null) */
  size: string | null
}
interface MapResponse { total: number; truncated: boolean; companies: MapCompany[] }

// 받은 지도 자료는 탭을 오갈 때도 기억해 두었다가 바로 그린다(전국이면 회사 5천 곳 가까이). 그리고 뒤에서 다시 물어
// 새 것으로 바꾼다 — 서버가 ETag 를 달아 바뀐 게 없으면 304 로 끝난다. 같은 조건을 동시에 두 번 묻지 않는다.
const MAP_KEEP = 8
/** 받은 지 이만큼 안 된 자료는 다시 묻지 않는다 — router 가 미리 받은 직후 화면이 또 묻지 않게 */
const MAP_FRESH_MS = 30_000
const mapDone = new Map<string, { at: number; data: MapResponse }>()
const mapInflight = new Map<string, Promise<MapResponse>>()
function fetchMap(qs: string): Promise<MapResponse> {
  let p = mapInflight.get(qs)
  if (!p) {
    p = apiGet<MapResponse>(`/api/jobs/map?${qs}`)
      .then(data => {
        mapDone.delete(qs); mapDone.set(qs, { at: Date.now(), data })
        if (mapDone.size > MAP_KEEP) mapDone.delete(mapDone.keys().next().value!)
        return data
      })
      .finally(() => mapInflight.delete(qs))
    mapInflight.set(qs, p)
  }
  return p
}

/** 채용 지도 주소(?region=…&district=…&keyword=…&career=…&size=…)의 거르기 — 지도 화면과 미리 받기(router)가 같이 쓴다 */
export function mapFilter(query: URLSearchParams) {
  const filter = emptyFilter()
  filter.unverified = 'hide'
  filter.query = query.get('keyword') || ''
  const region = query.get('region'), district = query.get('district'), career = query.get('career'), size = query.get('size')
  if (region) filter.regions.add(region)
  if (district) filter.districts.add(district)
  if (career) filter.careers.add(career)
  if (size) filter.sizes.add(size as never)
  return filter
}

/** 지도 자료의 질의 — 목록과 같은 조건이되 쪽·limit 는 뺀다 */
export function mapQsOf(filter: ReturnType<typeof emptyFilter>) {
  const p = toParams(filter, false, 0)
  p.delete('page'); p.delete('limit')
  return p.toString()
}

/** 지도 화면 코드가 내려오기 전에 자료부터 받기 시작한다(router). 실패는 화면의 useMapCompanies 가 다시 물어 보여 준다 */
export function prefetchMap(qs: string) {
  fetchMap(qs).catch(() => undefined)
}

export function useMapCompanies(qs: string) {
  const [state, setState] = useState<{ qs: string; data: MapResponse | null; error?: boolean }>({ qs: '', data: null })
  useEffect(() => {
    const kept = mapDone.get(qs)
    if (kept && Date.now() - kept.at < MAP_FRESH_MS) return
    let alive = true
    fetchMap(qs)
      .then(data => { if (alive) setState({ qs, data }) })
      .catch(() => { if (alive) setState({ qs, data: mapDone.get(qs)?.data ?? null, error: !mapDone.has(qs) }) })
    return () => { alive = false }
  }, [qs])
  if (state.qs === qs) return { data: state.data, loading: false, error: !!state.error }
  const kept = mapDone.get(qs)
  return kept ? { data: kept.data, loading: false, error: false } : { data: null, loading: true, error: false }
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
