import { useEffect, useState } from 'react'
import { useStars } from '../../jobs/hooks/useStars'
import { gapApi, type GapView } from '../gap/api'
import { fitApi } from '../fit/api'
import { CompanySearch } from '../gap/GapView'
import { paths } from '../../../utils/urls'
import { onLinkClick } from '../../../utils/navigation'
import { pillLine } from '../components/styles'
import { JobCheck } from './JobCheck'
import { useCheckJobs, SIZE, type Summary } from './useCheckJobs'

type Tab = 'fit' | 'stars' | 'all' | 'checked' | 'company'
type Props = { rid: number; version: number; onCompany: (id: number) => void }

export function CheckJobs({ rid, version, onCompany }: Props) {
  const stars = useStars()
  const [search, type] = useState('')
  const [tab, choose] = useState<Tab>('fit')
  const [fit, setFit] = useState<string[] | 'failed' | null>(null)
  const [fitStacks, setFitStacks] = useState<string[]>([])
  const [page, setPage] = useState(1)
  const [history, setHistory] = useState<Summary[] | null>(null)
  const [historyError, setHistoryError] = useState(false)
  const [recent, setRecent] = useState<Summary[]>([])
  const [target, open] = useState<{ key: string; title: string } | null>(null)
  useEffect(() => {
    let live = true
    gapApi.checked(rid, version).then(rows => { if (live) setHistory(rows) }, () => { if (live) setHistoryError(true) })
    fitApi.companies(rid).then(list => {
      if (!live) return
      setFit(list.cards.map(c => c.posting.key))
      setFitStacks([...new Set(list.cards.flatMap(c => c.stacksMet))].slice(0, 2))
    }, () => { if (live) setFit('failed') })
    return () => { live = false }
  }, [rid, version])
  const fitKeys = Array.isArray(fit) ? fit : []
  const records = [...recent, ...(history ?? []).filter(r => !recent.some(x => x.key === r.key))]
  const firstVisit = tab === 'stars' && !stars.busy && !stars.keys.length
  const keys = tab === 'fit' ? fitKeys : firstVisit ? null : tab === 'stars' ? stars.keys : tab === 'checked' ? records.map(r => r.key) : tab === 'company' ? [] : null
  const number = firstVisit ? 1 : keys ? Math.min(page, Math.max(1, Math.ceil(keys.length / SIZE))) : page
  const { data, loading, retry } = useCheckJobs(keys, search.trim(), number)
  const tabs: [Tab, string][] = [['fit', '맞춤 공고' + (Array.isArray(fit) ? ' ' + fit.length : '')], ['stars','관심 공고 ' + stars.keys.length], ['all','전체 공고'], ['checked','검사 완료 ' + records.length], ['company','회사별 보기']]
  function switchTo(next: Tab) {
    choose(next)
    setPage(1)
    type('')
  }
  function checked(id: number, result: GapView) {
    if (id !== rid || !target || version !== result.version?.seq) return
    const required = result.lines.filter(l => l.kind === 'required')
    const req = result.verdict?.required
    const summary = req
      ? { key: target.key, total: req.total, met: req.met, ev: req.thin, label: result.verdict!.label, band: result.verdict!.band,
          reason: result.verdict!.reasons[0]?.text }
      : { key: target.key, total: required.length, met: required.filter(l => l.status === 'met' && !l.evidenceOnly).length, ev: required.filter(l => l.evidenceOnly).length }
    setRecent(prev => [summary, ...prev.filter(row => row.key !== target.key)])
  }
  return <div className="check-jobs space-y-3">
    {tab !== 'company' && <input type="search" placeholder="회사명, 공고명, 기술로 전체 공고 검색" aria-label="전체 공고 검색"
      className="min-h-12 w-full rounded-xl border border-(--color-border) bg-white px-4"
      value={search} maxLength={100} onChange={e => { type(e.target.value); setPage(1); choose('all') }} />}
    <div className="flex flex-wrap gap-2">
      {tabs.map(([key, text]) => <button key={key} type="button" className="check-filter" aria-pressed={tab === key} onClick={() => switchTo(key)}>{text}</button>)}
    </div>
    {firstVisit && <p className="text-sm">아직 담은 공고가 없어요. 전체 공고에서 별표를 눌러 관심 공고를 모아 보세요.</p>}
    {stars.imports.length > 0 && <p className="text-sm">이 브라우저에서 저장한 별표 {stars.imports.length}건이 있어요.
      <button type="button" className="ml-2 underline" disabled={stars.busy} onClick={() => {
        if (window.confirm('공용 기기라면 본인의 관심 공고인지 확인하세요. 이 브라우저의 별표를 현재 계정으로 옮길까요?')) void stars.importLocal()
      }}>내 계정으로 가져오기</button></p>}
    {stars.error && <p role="alert" className="text-sm">{stars.error}</p>}
    {tab === 'company' ? <CompanySearch onClose={() => switchTo('stars')} onPick={c => onCompany(c.id)} /> : <>
      {historyError && tab === 'checked' && <p role="alert">이전 검사 기록을 불러오지 못했어요. 이번 화면에서 검사한 결과만 표시합니다.</p>}
      {tab === 'fit' && <p className="text-sm text-(--color-muted)">
        {Array.isArray(fit) ? `맞춤 공고 ${fit.length}건 — 이력서의 직군·기술·연차가 맞는 회사만 회사마다 한 건씩 골랐어요.` : '이력서의 기술·경력·관심 분야에 맞는 모집 중 공고를 먼저 보여 줘요.'}
        {fitStacks.length > 0 && <button type="button" className="ml-2 font-bold text-(--color-navy) underline" onClick={() => { type(fitStacks.join(' ')); setPage(1); choose('all') }}>{fitStacks.join('·')} 공고 더 찾기 →</button>}
      </p>}
      {tab === 'fit' && fit === 'failed' && <p role="alert" className="text-sm">맞춤 공고를 불러오지 못했어요. 전체 공고에서 검색해 보세요.</p>}
      {loading || (tab === 'fit' && fit === null) || (tab === 'stars' && stars.busy && !stars.keys.length) || (tab === 'checked' && !history && !historyError)
        ? <p role="status">공고를 확인하고 있어요…</p>
        : !data ? <p role="alert">공고를 불러오지 못했어요. <button className={pillLine} type="button" onClick={retry}>다시 시도</button></p>
        : !data.rows.length ? <div className="rounded-xl bg-white p-5 text-sm">
          {tab === 'fit' ? '이력서에 맞는 모집 중 공고를 아직 못 찾았어요. 기술·경력 칸을 채우면 늘어요.' : tab === 'stars' ? '잡리스트나 공고 상세에서 별표를 누르면 여기에 모여요.' : tab === 'checked' ? '이 이력서 버전으로 확인한 공고가 없어요.' : '검색 결과가 없어요.'}
          <button type="button" className="ml-2 font-bold text-(--color-navy) underline" onClick={() => switchTo('all')}>전체 공고 보기 →</button>
        </div> : <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {data.rows.map(({ job, key }) => {
              const summary = records.find(r => r.key === key)
              const saved = stars.has(key)
              const percent = summary?.total ? Math.round(100 * summary.met / summary.total) : null
              return <article key={key} className="check-card">
                <div className="flex items-center gap-2">
                  <span className="check-monogram" aria-hidden>{job?.company?.trim().charAt(0) || '·'}</span>
                  <b className="min-w-0 flex-1 truncate text-sm">{job?.company || key}</b>
                  <button type="button" className="check-star" disabled={stars.busy} aria-label={(job?.title || key) + (saved ? ' 관심 공고 해제' : ' 관심 공고 추가')} aria-pressed={saved} onClick={() => void stars.toggle(key)}>{saved ? '★' : '☆'}</button>
                </div>
                {!job ? <p>내려간 공고입니다.</p> : <>
                  <a href={paths.job(job)} onClick={onLinkClick(paths.job(job))} className="font-bold hover:underline">{job.title}</a>
                  <p className="text-xs text-(--color-muted)">{[job.career, job.location, job.status === 'closed' ? '마감' : job.deadline_date].filter(Boolean).join(' · ')}</p>
                  <div className="check-summary">
                    {summary?.label && <b className="block" data-band={summary.band}>{summary.label}</b>}
                    {summary?.reason && <span className="line-clamp-2 block">{summary.reason}</span>}
                    {summary?.stale && !summary.label && <span className="block">결과 보기로 판정 갱신</span>}
                    {summary ? percent === null ? '추출한 필수 요건 없음' : <>
                      <span>필수 근거 {summary.met}/{summary.total}{summary.ev ? ` (약함 ${summary.ev})` : ''}</span>
                      <span role="progressbar" aria-label="필수 요건 근거 확인 비율" aria-valuemin={0} aria-valuemax={summary.total} aria-valuenow={summary.met} className="check-bar">
                        <span style={{ width: percent + '%' }} />
                      </span>
                    </> : <><b>공고 기술</b><br />{job.tech_stack?.slice(0,3).join(' · ') || '상세 공고에서 확인하세요'}</>}
                  </div>
                  <div className="flex flex-wrap items-center gap-2 text-sm">
                    <a className="rounded-lg border border-(--color-border) px-2 py-2" href={paths.job(job)} onClick={onLinkClick(paths.job(job))}>공고 상세</a>
                    <button type="button" className="flex-1 rounded-lg bg-(--color-navy) p-2 font-bold text-white" onClick={() => open({ key, title: job.title })}>{summary ? '결과 보기' : 'AI 검사하기'}</button>
                  </div>
                </>}
              </article>
            })}
          </div>
          {firstVisit && <button type="button" className={pillLine} onClick={() => switchTo('all')}>전체 공고 더 보기 →</button>}
          {!firstVisit && data.total > SIZE && <div className="flex items-center justify-center gap-4 text-sm">
            <button type="button" disabled={number <= 1} onClick={() => setPage(number-1)}>← 이전</button>
            <span>{number} / {Math.ceil(data.total/SIZE)}</span>
            <button type="button" disabled={number*SIZE >= data.total} onClick={() => setPage(number+1)}>다음 →</button>
          </div>}
        </>}
      <small className="block text-(--color-muted)">최근 검사에서 근거를 찾은 필수 요건의 비율이에요. 결과를 열면 최신 공고로 다시 비교해요.</small>
    </>}
    {target && <JobCheck jobKey={target.key} rid={rid} title={target.title} onClose={() => open(null)} onChecked={checked} />}
  </div>
}
