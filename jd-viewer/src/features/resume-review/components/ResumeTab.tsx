import { CheckHome } from '../ai-check/CheckHome'
import { useEffect, useMemo, useState } from 'react'
import { navigate, useRoute, useSetQueries } from '../../../utils/navigation'
import { reviewApi, ReviewError, type Consents } from '../api'
import { gapParam, parseGap } from '../gap/utils'
import { useResumes, type ResumeListRow } from '../hooks/useResume'
import { OptionalRows, type OptionalKind } from './EntryNotice'
import { isActive, requestText, requestUi, shortDate, type RequestUi } from '../utils/reviewState'
import { ResumeForm } from './ResumeForm'
import { FilePick, PageDrop } from './FileImport'
import { alertText, pillLine } from './styles'
import { Workspace } from './Workspace'

const MAX_RESUMES = 10

/**
 * `/me?tab=resume` — 내 이력서. `&id=<n>` 이 있으면 그 이력서의 작업 화면(글 + AI 점검), 없으면 목록.
 * 주소에는 이력서 번호만 싣는다(글은 싣지 않는다).
 * · 로그인이 풀렸으면 `/me` 의 다른 탭처럼 로그인으로 보낸다.
 * · 이 계정에 기능이 켜지지 않았으면(서버가 404) '준비 중' 한 줄만 보인다.
 */
export function ResumeTab({ onChanged, aiCheck = false }: { aiCheck?: boolean; onChanged?: () => void }) {
  const route = useRoute()
  const setQueries = useSetQueries()
  const raw = Number(route.query.get('id'))
  const rid = Number.isInteger(raw) && raw > 0 ? raw : null
  const gapRaw = route.query.get('gap')
  const gap = useMemo(() => parseGap(gapRaw), [gapRaw])
  const [gate, setGate] = useState<RequestUi | null>(null)

  useEffect(() => {
    if (gate?.name !== 'login') return
    const back = `/me?tab=${aiCheck ? 'ai-check' : 'resume'}${rid ? `&id=${rid}` : ''}${rid && gap ? `&gap=${encodeURIComponent(gapParam(gap))}` : ''}`
    navigate(`/login?next=${encodeURIComponent(back)}`, { replace: true })
  }, [gate, rid, gap, aiCheck])

  if (gate?.name === 'login') return null
  if (gate?.name === 'not_enabled') return <p className="py-16 text-center text-sm text-(--color-muted)">준비 중이에요.</p>

  if (aiCheck && (!rid || !gap))
    return <CheckHome key={rid} rid={rid} onGate={setGate}
      onResume={id => setQueries({ tab: 'resume', id: id ? String(id) : null, gap: null, view: null }, { push: true })}
      onSelect={id => setQueries({ id: String(id), gap: null, view: null }, { push: true })}
      onCompany={companyId => setQueries({ gap: gapParam({ kind: 'company', companyId, role: '' }) }, { push: true })} />

  if (rid != null)
    return (
      <Workspace
        key={rid}
        rid={rid}
        gap={gap}
        onGap={(t, opts) => setQueries({ gap: t ? gapParam(t) : null }, { push: !opts?.replace })}
        onBack={() => setQueries({ id: null, gap: null, view: null }, { push: true })}
        onGate={setGate}
        onChanged={onChanged}
      />
    )
  // 목록에서 열 때는 이전 문서의 자기소개서·작성 자료·빈칸 화면을 이어받지 않는다.
  return (
    <ResumeList
      onOpen={(id) => setQueries({ tab: 'resume', id: String(id), view: null, gap: null }, { push: true })}
      onGate={setGate}
      onChanged={onChanged}
    />
  )
}

function ResumeList({ onOpen, onGate, onChanged }: { onOpen: (rid: number) => void; onGate: (ui: RequestUi) => void; onChanged?: () => void }) {
  const { rows, gate, consents, reload } = useResumes()
  const [adding, setAdding] = useState(false)
  // 화면에 끌어다 놓거나 '파일로 가져오기'로 고른 파일(시안 v10) — 새 이력서로 가져온다.
  const [imported, setImported] = useState<{ file: File; n: number } | null>(null)
  const importFile = (file: File) => {
    setImported((cur) => ({ file, n: (cur?.n ?? 0) + 1 }))
    setAdding(true)
  }
  const close = () => {
    setAdding(false)
    setImported(null)
  }

  useEffect(() => {
    if (gate && (gate.name === 'login' || gate.name === 'not_enabled')) onGate(gate)
  }, [gate, onGate])

  if (gate && !rows)
    return gate.name === 'login' || gate.name === 'not_enabled' ? null : (
      <p className={`py-16 text-center ${alertText}`}>
        이력서를 불러오지 못했어요. {requestText(gate)}{' '}
        <button type="button" onClick={() => void reload()} className="text-(--color-navy) underline underline-offset-2">
          다시 시도
        </button>
      </p>
    )
  if (!rows) return <p className="py-16 text-center text-sm text-(--color-muted)">불러오는 중…</p>

  // 안내를 아직 확인하지 않았으면(또는 안내 글이 바뀌었으면) 저장 전에 안내를 보여 준다.
  const firstTime = !consents.resume_notice?.active
  const saved = (id: number) => {
    close()
    onChanged?.()
    onOpen(id)
  }

  const form = (cancel: boolean) => (
    <ResumeForm
      key={imported ? `f${imported.n}` : 'new'}
      mode="new"
      showNotice={firstTime}
      consents={consents}
      importFile={imported?.file ?? null}
      onSaved={saved}
      onCancel={cancel || imported ? close : undefined}
      onGate={onGate}
    />
  )
  if (rows.length === 0)
    return (
      <PageDrop onFile={importFile}>
      <div className="max-w-[1120px] space-y-5">
        <div>
          <h2 className="text-xl font-bold text-(--color-text)">
            이력서 <span className="ml-1 text-sm font-normal text-(--color-muted)">0개</span>
          </h2>
          <p className="mt-2 break-keep text-sm text-(--color-muted)">아직 이력서가 없어요. 아래 칸에 적거나 이미 쓴 이력서를 붙여넣어 저장하면 AI 점검을 받을 수 있어요. 적는 동안 자동 저장돼요.</p>
        </div>
        {form(false)}
      </div>
      </PageDrop>
    )

  const full = rows.length >= MAX_RESUMES
  return (
    <PageDrop onFile={importFile} disabled={full}>
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-bold text-(--color-text)">
          이력서{' '}
          <span className="ml-1 text-sm font-normal text-(--color-muted)">
            {rows.length}개 · {MAX_RESUMES}개까지
          </span>
        </h2>
        <span className="flex flex-wrap gap-2">
          {!full && !adding && (
            <FilePick onFile={importFile} className={pillLine}>
              파일로 가져오기
            </FilePick>
          )}
          <button type="button" aria-expanded={adding} disabled={full && !adding} onClick={() => (adding ? close() : setAdding(true))} className={pillLine}>
            {adding ? '닫기' : '+ 이력서 추가'}
          </button>
        </span>
      </div>
      {full && <p className="text-sm text-(--color-muted)">이력서는 {MAX_RESUMES}개까지 둘 수 있어요.</p>}
      {adding && (
        <div className="max-w-[1120px] border-l-2 border-(--color-navy) pl-4">
          {form(true)}
        </div>
      )}
      <ul className="divide-y divide-(--color-border-soft) border-y border-(--color-border-soft)">
        {rows.map((r) => (
          <Row key={r.id} r={r} onOpen={onOpen} />
        ))}
      </ul>
      <p className="break-keep text-sm text-(--color-muted)">고칠 때는 덮어쓰지 않고 새 버전으로 남겨요. 이력서 파일(PDF·워드·한글)을 이 화면에 끌어다 놓으면 문서로 가져와요 — 파일은 저장하지 않고 글자만 읽어요.</p>
      {!firstTime && <ConsentSettings consents={consents} reload={reload} onGate={onGate} />}
    </div>
    </PageDrop>
  )
}

/** 선택 동의 켜고 끄기 — 처음 저장 때 고른 것을 여기서 언제든 바꾼다(끄면 바로 철회). */
function ConsentSettings({ consents, reload, onGate }: { consents: Consents; reload: () => Promise<void>; onGate: (ui: RequestUi) => void }) {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  if (!consents.improve && !consents.gold_text) return null
  const toggle = async (kind: OptionalKind, on: boolean) => {
    const c = consents[kind]
    if (!c) return
    setBusy(true)
    setErr('')
    try {
      if (on) await reviewApi.putConsent(kind, c.current_version)
      else await reviewApi.deleteConsent(kind)
      await reload()
    } catch (e) {
      const ui: RequestUi = e instanceof ReviewError ? requestUi(e) : { name: 'error' }
      if (ui.name === 'login' || ui.name === 'not_enabled') onGate(ui)
      else setErr(`바꾸지 못했어요. ${requestText(ui)}`)
    } finally {
      setBusy(false)
    }
  }
  return (
    <section aria-labelledby="rr-consent-title" className="max-w-[720px] border-t border-(--color-border-soft) pt-5">
      <h3 id="rr-consent-title" className="text-base font-bold text-(--color-text)">
        선택 동의
      </h3>
      <OptionalRows consents={consents} value={{ improve: !!consents.improve?.active, gold_text: !!consents.gold_text?.active }} onChange={(k, on) => void toggle(k, on)} busy={busy} />
      {err && (
        <p role="alert" className={`mt-2 ${alertText}`}>
          {err}
        </p>
      )}
    </section>
  )
}

function Row({ r, onOpen }: { r: ResumeListRow; onOpen: (rid: number) => void }) {
  const latest = r.detail?.latest ?? null
  const nVersions = r.detail?.versions.length ?? 0
  const href = `/me?tab=resume&id=${r.id}`
  const open = (e: React.MouseEvent) => {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
    e.preventDefault()
    onOpen(r.id)
  }
  const job = r.job
  const jobNote = !job
    ? ''
    : isActive(job)
      ? ''
      : job.status === 'done'
        ? `점검 ${shortDate(job.finished_at ?? job.created_at)}${job.stale ? ' · 앞 버전 기준' : ''}`
        : job.status === 'failed'
          ? '지난 점검은 끝내지 못했어요'
          : ''
  return (
    <li className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1 py-4">
      <div className="min-w-0">
        <p className="flex flex-wrap items-baseline gap-x-2 text-base font-medium text-(--color-text)">
          {r.detail?.primary && <span className="rounded border border-(--color-text) px-1.5 text-xs font-bold">대표</span>}
          <a href={href} onClick={open} className="min-w-0 break-words hover:underline">
            {r.title}
          </a>
          {latest && (
            <span className="text-sm font-normal text-(--color-muted)">
              v{latest.seq} · 버전 {nVersions}개
            </span>
          )}
        </p>
        <p className="mt-0.5 text-sm text-(--color-muted)">
          {latest
            ? [shortDate(latest.created_at) && `${shortDate(latest.created_at)} 저장`, latest.char_count != null && `${latest.char_count.toLocaleString()}자`, jobNote].filter(Boolean).join(' · ')
            : `본문 없음${r.url ? ' · 링크만' : ''}`}
        </p>
      </div>
      <div className="flex items-center gap-3">
        {isActive(job) && <span className="text-sm font-medium text-(--color-navy)">점검 중</span>}
        <a href={href} onClick={open} className={pillLine} aria-label={`${r.title} ${latest ? '열기' : '글 적기'}`}>
          {latest ? '열기' : '글 적기'}
        </a>
      </div>
    </li>
  )
}
