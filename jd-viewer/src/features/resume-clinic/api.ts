import { docFetch } from '../../api/client'
import type { ClinicIndex, Edition } from './utils/resumeClinic'

/** 공개 카드 — catch_capture/resume_clinic 의 publish 가 구운 파일. 문서 API 먼저, 안 되면 정적 파일. */
export async function fetchClinicIndex(init?: RequestInit): Promise<ClinicIndex> {
  const r = await docFetch('/resume_clinic/index.json', init)
  if (!r.ok) throw new Error(`resume_clinic/index.json ${r.status}`)
  return (await r.json()) as ClinicIndex
}

/** 연도판 — "2026년 회사가 찾은 개발자". 없으면(첫 회차 전) null. */
export async function fetchEdition(year: number, init?: RequestInit): Promise<Edition | null> {
  const r = await docFetch(`/resume_clinic/editions/${year}.json`, init)
  if (r.status === 404) return null
  if (!r.ok) throw new Error(`edition ${year} ${r.status}`)
  return (await r.json()) as Edition
}
