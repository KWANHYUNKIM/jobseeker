import { useEffect, useState } from 'react'
import { ReviewError } from '../api'
import { CheckJobs } from './CheckJobs'
import { pillFill, pillLine } from '../components/styles'
import { requestUi, type RequestUi } from '../utils/reviewState'
import { loadSelection } from './selection'

type Props = {
  rid: number | null
  onGate: (ui: RequestUi) => void
  onResume: (id: number | null) => void
  onSelect: (id: number) => void
  onCompany: (id: number) => void
}

export function CheckHome({ rid, onGate, onResume, onSelect, onCompany }: Props) {
  const [data, setData] = useState<Awaited<ReturnType<typeof loadSelection>> | null>(null)
  const [attempt, setAttempt] = useState(0)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    let live = true
    loadSelection(rid).then(result => {
      if (live) setData(result)
    }).catch(error => {
      if (!live) return
      if (error instanceof ReviewError && error.status === 401) onGate(requestUi(error))
      else setFailed(true)
    })
    return () => { live = false }
  }, [rid, attempt, onGate])
  if (failed) return <div role="alert">이력서를 불러오지 못했어요. <button type="button" className={pillLine} onClick={() => { setFailed(false); setAttempt(attempt + 1) }}>다시 시도</button></div>
  if (!data) return <p role="status">저장된 이력서를 확인하고 있어요.</p>
  const { options, selected, version } = data
  const ready = selected && version !== null
  return <section aria-label="AI 검사 시작" className="mx-auto max-w-6xl space-y-5 py-4 text-(--color-text)">
    <div className="grid gap-4 rounded-2xl bg-(--color-band) p-4 sm:p-6 lg:grid-cols-[minmax(0,1fr)_420px] lg:items-center">
      <div>
        <h2 className="break-keep text-xl font-bold">공고를 고르면 서류 통과 가능성과 그 이유를 알려 줘요</h2>
        <p className="mt-1.5 break-keep text-sm text-(--color-muted)">지원 조건·직무 일치·필수 요건 근거를 보고, 고칠 문장과 면접 예상 질문까지 이어줘요. 판정은 요건 대조 추정이에요.</p>
      </div>
      <div className="rounded-xl border border-(--color-border) bg-white p-4">
        {options.length > 0 && <label className="block">
          <span className="text-[13px] font-bold text-[#474747]">검사할 이력서</span>
          <select className="mt-1.5 min-h-11 w-full rounded-lg border border-(--color-border) bg-white px-3" value={selected?.id ?? ''} onChange={e => onSelect(Number(e.target.value))}>
            <option disabled value="">이력서를 선택하세요</option>
            {options.map(row => <option key={row.id} value={row.id}>{row.title}</option>)}
          </select>
        </label>}
        {rid && !selected && <p role="status" className="mt-2 text-sm">이 이력서에 접근할 수 없어요. 다른 이력서를 선택하세요.</p>}
        {ready && <p className="mt-2 text-[13px] text-(--color-muted)">최근 저장한 v{version} 기준 · <button className="text-(--color-navy) underline underline-offset-2" type="button" onClick={() => onResume(selected.id)}>이력서 수정</button></p>}
        {(!options.length || (selected && version === null)) && <button type="button" className={`${pillFill} mt-2`} onClick={() => onResume(selected?.id ?? null)}>이력서 먼저 작성하기 →</button>}
      </div>
    </div>
    <div className="space-y-3">
      <h3 className="text-lg font-bold">검사할 공고</h3>
      {ready ? <CheckJobs rid={selected.id} version={version} onCompany={onCompany} />
        : <p className="rounded-xl border border-dashed border-(--color-border) p-5 text-sm text-(--color-muted)">내용을 저장한 이력서를 선택하면 공고 검색이 열려요.</p>}
    </div>
  </section>
}
