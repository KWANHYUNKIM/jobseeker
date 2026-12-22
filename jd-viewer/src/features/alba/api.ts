import { docFetch, getJson } from '../../api/client'
import { MARKETING, type AlbaData } from './utils/alba'

/**
 * 컴퓨터 알바 모음 전량. 크롤 단계가 구운 alba.json 을 문서 API(`/api/docs/alba.json`)로 먼저,
 * 안 되면 정적 파일로 읽는다.
 */
export async function fetchAlba(init?: RequestInit): Promise<AlbaData> {
  const r = await docFetch('/alba.json', init)
  if (!r.ok) throw new Error(`alba.json ${r.status}`)
  const data = (await r.json()) as AlbaData
  // 새 분류가 정적 파일에 먼저 반영되고 문서 API에는 아직 없을 수 있다.
  if (!data.categories.includes('AI 제작·평가') && r.url.includes('/api/docs/')) {
    try {
      const file = await getJson<AlbaData>('/alba.json', init)
      if (file.updated_at >= data.updated_at && file.categories.includes(MARKETING) && file.categories.includes('AI 제작·평가')) return file
    } catch (error) {
      if (init?.signal?.aborted) throw error
    }
  }
  return data
}
