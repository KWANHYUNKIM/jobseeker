import { reviewApi } from '../api'

// 검사 시작 화면에는 이력서 본문과 연락처를 보관하지 않는다.
export async function loadSelection(rid: number | null) {
  const options = (await reviewApi.listResumes()).map(({ id, title }) => ({ id, title }))
  const selected = options.find(row => row.id === rid)
  if (!selected) return { options, selected: null, version: null }
  const { latest } = await reviewApi.getResume(selected.id)
  return { options, selected, version: latest?.seq ?? null }
}
