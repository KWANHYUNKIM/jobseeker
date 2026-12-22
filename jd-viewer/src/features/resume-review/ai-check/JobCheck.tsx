import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { reviewApi, type ResumeRow } from '../api'
import { gapApi, type GapView } from '../gap/api'
import { gapParam, lineSections, SECTION_HEAD } from '../gap/utils'
import { Glyph, StateChip } from '../gap/GapView'
import { Preparation } from '../gap/Preparation'
import { VerdictCard } from '../gap/Verdict'
import { PeerCard } from '../gap/Peers'
import { navigate } from '../../../utils/navigation'
import { pillFill, pillLine } from '../components/styles'
import './jobs.css'

type Props = {
  jobKey: string
  rid: number
  title?: string
  onClose: () => void
  onChecked?: (rid: number, view: GapView) => void
}

export function JobCheck({ jobKey, rid, title, onClose, onChecked }: Props) {
  const ref = useRef<HTMLDialogElement>(null)
  const [options, setOptions] = useState<ResumeRow[]>([])
  const [selected, select] = useState(rid)
  const [view, setView] = useState<GapView | null>(null)
  const [error, fail] = useState(false)
  const [attempt, retry] = useState(0)
  const callback = useRef(onChecked)
  useEffect(() => { callback.current = onChecked }, [onChecked])
  useEffect(() => {
    const dialog = ref.current!
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    dialog.showModal()
    let live = true
    reviewApi.listResumes().then(rows => { if (live) setOptions(rows) }).catch(() => {})
    return () => { live = false; dialog.close(); document.body.style.overflow = overflow }
  }, [])
  useEffect(() => {
    let live = true
    gapApi.view(selected, jobKey).then(data => {
      if (!live) return
      setView(data)
      if (data.version && data.status !== 'gone') callback.current?.(selected, data)
    }, () => { if (live) fail(true) })
    return () => { live = false }
  }, [jobKey, selected, attempt])
  const full = () => {
    onClose()
    navigate('/me?tab=ai-check&id=' + selected + '&gap=' + encodeURIComponent(gapParam({ kind: 'job', key: jobKey })))
  }
  const ready = view && view.status !== 'gone' && view.version
  const sections = ready ? lineSections(view) : null
  return createPortal(
    <dialog ref={ref} aria-labelledby="job-check-name" className="check-drawer" onCancel={onClose}
      onKeyDown={e => { if (e.key === 'Escape') e.stopPropagation() }}>
      <header className="check-drawer-head">
        <div className="flex items-center justify-between gap-2">
          <span className="text-[13px] font-bold text-(--color-navy)">공고별 AI 검사</span>
          <button type="button" className={pillLine} onClick={onClose}>닫기 ×</button>
        </div>
        <h2 id="job-check-name" className="mt-2 break-keep text-xl font-bold leading-snug">{view?.posting?.title || title || '공고별 이력서 검사'}</h2>
        {view?.posting?.company && <p className="mt-0.5 text-sm text-(--color-muted)">{view.posting.company}</p>}
        {options.length > 0 && <label className="mt-3 flex items-center gap-2 text-sm">
          <span className="shrink-0 text-(--color-muted)">비교할 이력서</span>
          <select className="min-h-10 min-w-0 flex-1 rounded-lg border border-(--color-border) bg-white px-2"
            value={selected} onChange={e => { setView(null); fail(false); select(Number(e.target.value)) }}>
            {options.map(r => <option key={r.id} value={r.id}>{r.title}</option>)}
          </select>
          {view?.version && <span className="shrink-0 text-(--color-muted)">v{view.version.seq}</span>}
        </label>}
      </header>
      <div className="check-drawer-body">
        {error ? <div className="space-y-2" role="alert"><p>검사를 불러오지 못했어요. 로그인 상태와 이용 권한을 확인하세요.</p>
          <button type="button" className={pillLine} onClick={() => { fail(false); retry(n => n + 1) }}>다시 시도</button></div>
        : !view ? <p role="status">공고 요건과 이력서를 비교하고 있어요…</p>
        : view.status === 'gone' ? <p>이 공고는 내려갔어요.</p>
        : !view.version ? <a className="block underline" href={'/me?tab=resume&id=' + selected}>이력서 내용 먼저 작성하기 →</a>
        : <>
          {view.status === 'no_lines' && <p className="mb-4">공고에서 요건을 추출할 수 없어요. 원문을 확인하세요.</p>}
          {view.verdict && <div className="mb-4"><VerdictCard verdict={view.verdict} compact /></div>}
          {view.peers && <div className="mb-4"><PeerCard peers={view.peers} /></div>}
          <Preparation key={jobKey} view={view} onLine={full} />
          {sections && (['required', 'preferred'] as const).map(k => sections[k].length > 0 && <section key={k} className="mt-6">
            <h3 className="text-base font-bold">{SECTION_HEAD[k]} {sections[k].length}줄</h3>
            <ul className="mt-2 divide-y divide-(--color-border-soft) rounded-xl border border-(--color-border)">
              {sections[k].map(l => <li key={l.kind + l.hash} className="grid grid-cols-[22px_minmax(0,1fr)_auto] items-start gap-x-2.5 px-3 py-2.5 text-sm">
                <Glyph l={l} />
                <span className="break-keep leading-relaxed">{l.text}</span>
                <StateChip l={l} />
              </li>)}
            </ul>
          </section>)}
        </>}
      </div>
      {ready && <footer className="check-drawer-foot">
        <button type="button" className={`${pillFill} w-full justify-center`} onClick={full}>작성 가이드와 준비 계획 전체 보기 →</button>
      </footer>}
    </dialog>, document.body)
}
