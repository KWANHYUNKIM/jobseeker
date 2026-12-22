import { useEffect, useId, useMemo, useRef, useState, type FocusEvent, type FormEvent } from 'react'
import { reviewApi, ReviewError, type Consents, type Draft, type DraftTarget } from '../api'
import { useAutosave } from '../hooks/useAutosave'
import { autosaveText } from '../utils/autosave'
import { pastedSections, pasteToForm, type PasteLine } from '../utils/pasteSplit'
import {
  blockIssues,
  careerHasContent,
  emptyForm,
  normalizeForm,
  hasLeftover,
  parseSections,
  projectHasContent,
  sameForm,
  serialize,
  serializeContact,
  serializeSection,
  stripKeys,
  type ResumeFormState,
} from '../utils/resumeBlocks'
import { requestText, requestUi, shortDate, type RequestUi } from '../utils/reviewState'
import { BODY_MAX, charCount, CONTACT_MAX, ISSUE_TEXT, REVIEW_MIN, SECTION_KEYS, SECTION_LABEL, TITLE_MAX, totalChars, validateForm, type Sections } from '../utils/sections'
import { EntryNotice, type OptionalConsents } from './EntryNotice'
import { TextField } from './FormParts'
import { CareerSection, ContactSection, EduSection, IntroSection, ProjectSection, SkillSection, type SectionProps } from './FormSections'
import { FORM_SECTION_LABEL, SECTION_ORDER, sectionId, type FormSection } from '../utils/formSections'
import { PasteSplit } from './PasteSplit'
import { titleFromFile } from '../utils/fileRead'
import { AiCheckPanel } from './AiCheckPanel'
import { withPrefill } from '../gap/utils'
import { alertText, hintText, mutedLink, pillFill, pillLine } from './styles'

type Body = { sections: Sections; contact: string }
type Summary = { id: string; text: string }

const sameBody = (a: Body, b: Body) => a.contact === b.contact && SECTION_KEYS.every((k) => a.sections[k] === b.sections[k])

/** 목차의 상태 글(‘2곳’, ‘적는 중’) — 색이 아니라 글로. */
function sectionState(f: ResumeFormState, s: FormSection): string {
  switch (s) {
    case 'contact': {
      const n = [f.contact.name, f.contact.phone, f.contact.email].filter((x) => x.trim()).length
      return n === 3 ? '다 적음' : n || f.contact.extra.trim() ? '적는 중' : '비어 있음'
    }
    case 'intro': {
      const n = f.intro.split(/(?<=[.!?。])\s+|\n+/).filter((x) => x.trim()).length
      return n ? `${n}문장` : '비어 있음'
    }
    case 'career': {
      const n = f.career.filter(careerHasContent).length
      return n ? `${n}곳` : f.careerExtra.trim() ? '적는 중' : '비어 있음'
    }
    case 'project': {
      const n = f.project.filter(projectHasContent).length
      return n ? `${n}개` : f.projectExtra.trim() ? '적는 중' : '비어 있음'
    }
    case 'skill': {
      const n = f.skill.filter((g) => g.items.length).length
      return n ? `${n}묶음` : f.skillExtra.trim() ? '적는 중' : '비어 있음'
    }
    case 'edu':
      return serializeSection(f, 'edu') ? '적는 중' : '비어 있음'
  }
}

/**
 * 이력서 글 적기 — 시안 A(칸 나눈 한 페이지) + 두 번째 입구 C(파일 올리기·붙여넣어 채우기, 시안 v9).
 * 칸(회사·프로젝트 블록, 기술 묶음, 학교·자격·어학, 연락처)은 저장할 때 정해진 글 모양으로 바뀐다(`utils/resumeBlocks`) —
 * 서버 계약은 그대로 다섯 칸 글 + 연락처 글이다. 저장은 늘 **새 버전**이다(덮어쓰지 않는다). 파일은 받지 않는다.
 * 적는 동안은 **서버에 자동 저장**한다(027 초안) — 글은 브라우저 저장소·주소·console 에 두지 않는다.
 */
export function ResumeForm({
  mode,
  rid,
  title: fixedTitle,
  initial,
  factSections,
  baseSeq,
  prefill,
  showNotice,
  consents,
  onSaved,
  onCancel,
  onGate,
  importFile = null,
}: {
  /** 화면에 끌어다 놓은 파일(시안 v10) — 있으면 바로 그 파일을 읽어 문서로 연다. */
  importFile?: File | null
  /** 빈칸 화면의 '이력서에 넣기' — 읽어 들인 폼에 블록을 더해 연다(기준 글은 그대로라 저장할 것이 생긴다). */
  prefill?: (f: ResumeFormState) => ResumeFormState
  /** new = 이력서를 새로 만든다 · body = 이름만 있던 이력서에 글을 처음 적는다 · version = 있던 글에서 새 버전을 쓴다 */
  mode: 'new' | 'body' | 'version'
  rid?: number
  title?: string
  initial?: Body
  factSections?: Sections
  /** 이 글이 어느 버전에서 출발했는지 — 그 사이 다른 창에서 저장했으면 서버가 409 로 알려 준다. */
  baseSeq?: number
  /** 처음 저장 전 안내를 보여 줄까(아직 안내를 확인한 적이 없을 때). */
  showNotice: boolean
  /** 안내·동의 문구와 판 — 서버가 준 것. */
  consents: Consents
  onSaved: (rid: number) => void
  onCancel?: () => void
  /** 로그인 풀림·기능 꺼짐처럼 이 폼이 처리할 수 없는 상태. */
  onGate: (ui: RequestUi) => void
}) {
  const uid = useId()
  const target: DraftTarget = mode === 'new' ? null : (rid ?? null)
  const [start] = useState<ResumeFormState>(() => (initial ? parseSections(initial.sections, initial.contact) : emptyForm()))
  const baseline = useMemo(() => serialize(start), [start])
  const [form, setForm] = useState<ResumeFormState>(() =>
    factSections && initial ? parseSections(factSections, initial.contact) : prefill ? prefill(start) : start)
  const [title, setTitle] = useState(fixedTitle ?? (importFile && mode === 'new' ? titleFromFile(importFile.name) : ''))
  const [gen, setGen] = useState(0)
  const [stage, setStage] = useState<'form' | 'paste'>(importFile ? 'paste' : 'form')
  const [optional, setOptional] = useState<OptionalConsents>({ improve: false, gold_text: false })
  const [tried, setTried] = useState(false)
  const [showSummary, setShowSummary] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [current, setCurrent] = useState<FormSection>('career')
  const [previewOpen, setPreviewOpen] = useState(false)
  const [offer, setOffer] = useState<Draft | null>(null)
  const [ready, setReady] = useState(false)
  const [focusReq, setFocusReq] = useState<{ id: string; caret?: 'end'; n: number } | null>(null)
  // 이름만 만들어지고 글 저장이 실패했을 때, 다시 누르면 같은 이력서에 저장한다(이름이 두 번 생기지 않게).
  const createdRid = useRef<number | null>(null)
  // 저장하려는데 다른 창이 먼저 새 버전을 냈을 때(409) — 적은 글은 그대로 두고, 그 다음 버전으로 저장할지 묻는다.
  const [base, setBase] = useState<number | undefined>(baseSeq)
  const [conflict, setConflict] = useState(false)
  const lastPaste = useRef<Body | null>(null)
  const topRef = useRef<HTMLDivElement>(null)

  const { state: auto, saver } = useAutosave(target, () => ({ form: stripKeys(form), title: mode === 'new' ? title : '', base_seq: mode === 'new' ? null : (base ?? null) }))

  // 열 때 한 번 — 서버에 이어 쓸 초안이 있나. 고르기 전에는 자동 저장하지 않는다(초안을 덮지 않게).
  useEffect(() => {
    let live = true
    reviewApi.getDraft(target).then(
      (d) => {
        if (!live) return
        if (d && normalizeForm(d.form)) setOffer(d)
        else setReady(true)
      },
      () => live && setReady(true),
    )
    return () => {
      live = false
    }
  }, [target])

  // 블록을 더하거나 옮기거나 뺀 뒤 초점을 둘 곳(렌더가 끝난 다음).
  useEffect(() => {
    if (!focusReq) return
    const el = document.getElementById(focusReq.id) as HTMLInputElement | null
    if (!el) return
    el.focus()
    if (focusReq.caret === 'end' && typeof el.setSelectionRange === 'function' && typeof el.value === 'string') {
      try {
        el.setSelectionRange(el.value.length, el.value.length)
      } catch {
        // select·checkbox 는 커서가 없다
      }
    }
  }, [focusReq])
  const focus = (id: string, caret?: 'end') => setFocusReq((r) => ({ id, caret, n: (r?.n ?? 0) + 1 }))

  const up: SectionProps['up'] = (fn) => {
    setForm((f) => fn(f))
    if (ready) saver.touch()
  }

  const body = useMemo(() => serialize(form), [form])
  // 저장 전 AI 글 검사 — 검사한 뒤 글이 바뀌었는지 알려고 쓰는 열쇠(메모리에만).
  const aiKey = useMemo(() => JSON.stringify(body.sections), [body])
  const aiCheck = (
    <AiCheckPanel compact title="저장 전에 AI 글 검사" buttonLabel="검사" run={() => reviewApi.aiCheckText(body.sections)} textKey={aiKey} />
  )
  const total = totalChars(body.sections)
  const over = total > BODY_MAX
  const unchanged = sameBody(body, baseline)

  // 저장 전 검사 — 칸 밑 오류(블록·형식) + 맨 위 요약. 처음 저장을 누른 뒤부터 보인다.
  const check = useMemo(() => {
    const fieldErrs: Record<string, string> = {}
    const summary: Summary[] = []
    if (mode === 'new') {
      const t = validateForm({ title, sections: body.sections, contact: '' }).find((i) => i === 'title_required' || i === 'title_too_long')
      if (t) {
        fieldErrs[`${uid}-title`] = ISSUE_TEXT[t]
        summary.push({ id: `${uid}-title`, text: ISSUE_TEXT[t] })
      }
    }
    let needOne = ''
    if (!body.sections.career.trim() && !body.sections.project.trim()) {
      needOne = '경력이나 프로젝트 가운데 하나는 꼭 적어 주세요 — 회사 이름과 한 일 한 줄이면 돼요.'
      summary.push({ id: `${sectionId(uid, 'career')}-h`, text: ISSUE_TEXT.career_or_project_required })
    }
    for (const i of blockIssues(form)) {
      const id = `${uid}-${i.id}`
      if (!fieldErrs[id]) {
        fieldErrs[id] = i.text
        summary.push({ id, text: i.text })
      }
    }
    if (total > BODY_MAX) summary.push({ id: `${uid}-total`, text: ISSUE_TEXT.body_too_long })
    if (charCount(serializeContact(form.contact)) > CONTACT_MAX) summary.push({ id: `${sectionId(uid, 'contact')}-h`, text: ISSUE_TEXT.contact_too_long })
    return { fieldErrs, summary, needOne }
  }, [form, body, title, total, mode, uid])
  const errs = tried ? check.fieldErrs : {}
  const forceOpen = useMemo(() => new Set(tried ? Object.keys(check.fieldErrs).map((id) => id.slice(uid.length + 1).split('-')[0]) : []), [tried, check, uid])

  const failed = (e2: unknown) => {
    saver.resume()
    const ui: RequestUi = e2 instanceof ReviewError ? requestUi(e2) : { name: 'error' }
    if (ui.name === 'login' || ui.name === 'not_enabled') onGate(ui)
    else if (ui.name === 'conflict') {
      setBase(ui.currentSeq ?? undefined)
      setConflict(true)
    } else setError(requestText(ui))
    requestAnimationFrame(() => topRef.current?.focus())
  }

  const save = async (baseNow: number | undefined, paste?: Body) => {
    if (busy) return
    setError('')
    setConflict(false)
    const payload: Body = paste ?? body
    if (paste) {
      lastPaste.current = paste
      const found = validateForm({ title: mode === 'new' ? title : fixedTitle || '이력서', sections: paste.sections, contact: paste.contact })
      if (found.length) {
        setError(found.map((i) => ISSUE_TEXT[i]).join(' '))
        return
      }
    } else {
      lastPaste.current = null
      setTried(true)
      if (check.summary.length) {
        setShowSummary(true)
        requestAnimationFrame(() => topRef.current?.focus())
        return
      }
      setShowSummary(false)
      if (mode === 'version' && unchanged) {
        setError('바뀐 글이 없어요. 같은 글은 새 버전으로 저장되지 않아요.')
        requestAnimationFrame(() => topRef.current?.focus())
        return
      }
    }
    setBusy(true)
    // 자동 저장을 멈추고(보내는 중인 것은 기다린다) 판을 저장한다 — 판이 저장되면 서버가 그 이력서의 초안을 지운다.
    await saver.stop()
    try {
      let id = rid ?? createdRid.current
      if (id == null) {
        id = (await reviewApi.createResume(title.trim())).id
        createdRid.current = id
      }
      if (showNotice) {
        // 안내 블록이 화면에 보인 채로 저장을 눌렀다 = 안내를 봤다는 기록을 남긴다(체크 없는 고지). 판은 서버가 준 그대로.
        if (consents.resume_notice) await reviewApi.putConsent('resume_notice', consents.resume_notice.current_version)
        if (optional.improve && consents.improve) await reviewApi.putConsent('improve', consents.improve.current_version)
        if (optional.gold_text && consents.gold_text) await reviewApi.putConsent('gold_text', consents.gold_text.current_version)
      }
      await reviewApi.saveBody(id, { ...payload, source: paste ? 'paste' : 'form', ...(baseNow != null ? { base_seq: baseNow } : {}) })
      // 새 이력서의 초안은 이력서가 생겼으니 끝났다(이력서의 초안은 서버가 판 저장 때 지운다).
      if (mode === 'new') void reviewApi.deleteDraft(null).catch(() => {})
      onSaved(id)
    } catch (e2) {
      failed(e2)
    } finally {
      setBusy(false)
    }
  }

  const submit = (e: FormEvent) => {
    e.preventDefault()
    void save(base)
  }

  const resumeDraft = (d: Draft) => {
    const f = normalizeForm(d.form)
    // 이어 쓰기에도 '이력서에 넣기'로 더한 블록을 다시 얹는다 — 안 그러면 안내 문구만 남고 블록이 사라진다(R5 M1).
    if (f) setForm(withPrefill(f, prefill))
    if (f && prefill) requestAnimationFrame(() => saver.touch())
    if (mode === 'new' && d.title) setTitle(d.title)
    saver.setRev(d.rev)
    setGen((g) => g + 1)
    setOffer(null)
    setReady(true)
  }
  const discardDraft = (d: Draft) => {
    saver.setRev(d.rev)
    reviewApi.deleteDraft(target).then(
      () => saver.setRev(0),
      () => {},
    )
    setOffer(null)
    setReady(true)
  }

  const trackSection = (e: FocusEvent<HTMLDivElement>) => {
    const sec = (e.target as HTMLElement).closest('section[id]')
    const s = SECTION_ORDER.find((x) => sec?.id === sectionId(uid, x))
    if (s && s !== current) setCurrent(s)
    // 폰: 아래 고정 막대가 초점 칸을 가리지 않게(2.4.11).
    const el = e.target as HTMLElement
    if (window.innerWidth < 1024 && el.getBoundingClientRect().bottom > window.innerHeight - 96) el.scrollIntoView({ block: 'center' })
  }
  const jump = (s: FormSection) => {
    setCurrent(s)
    const h = document.getElementById(`${sectionId(uid, s)}-h`)
    if (!h) return
    const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    h.scrollIntoView({ block: 'start', behavior: calm ? 'auto' : 'smooth' })
    h.focus({ preventScroll: true })
  }
  // '이력서에 넣기'로 열었으면 채워 둔 프로젝트 칸으로 한 번 옮겨 준다.
  const jumped = useRef(false)
  useEffect(() => {
    if (!prefill || jumped.current) return
    jumped.current = true
    requestAnimationFrame(() => jump('project'))
  })

  const props: SectionProps = { f: form, up, errs, uid, focus, forceOpen }
  const filledBefore = !sameForm(form, emptyForm())
  const reviewable = total >= REVIEW_MIN && !over
  const meterText = over ? `${(total - BODY_MAX).toLocaleString()}자 넘었어요` : reviewable ? `${REVIEW_MIN}자를 넘어 AI 점검을 할 수 있어요` : `${(REVIEW_MIN - total).toLocaleString()}자 더 적으면 AI 점검을 할 수 있어요`
  const autoLine = (
    <p aria-live="polite" className={`flex min-h-6 flex-wrap items-center gap-x-2 text-[13px] ${auto.status === 'failed' || auto.status === 'conflict' ? 'text-[#c0392b]' : 'text-(--color-muted)'}`}>
      <span>{ready ? autosaveText(auto) || '적으면 자동 저장돼요' : ''}</span>
      {auto.status === 'failed' && (
        <button type="button" className="text-(--color-navy) underline underline-offset-2" onClick={() => void saver.retry()}>
          다시 시도
        </button>
      )}
      {auto.status === 'conflict' && (
        <button type="button" className="text-(--color-navy) underline underline-offset-2" onClick={() => void saver.overwrite()}>
          이 창의 글로 덮어쓰기
        </button>
      )}
    </p>
  )
  const saveNote = mode === 'version' && baseSeq != null ? `저장하면 v${baseSeq + 1}이 만들어져요. v${baseSeq}은 지워지지 않아요.` : '저장하면 v1이 만들어져요. 고칠 때는 덮어쓰지 않고 새 버전으로 남겨요.'
  const pasteLink = (
    <button type="button" className="inline-flex min-h-11 items-center text-left text-sm font-medium text-(--color-navy) underline underline-offset-2 lg:min-h-0" onClick={() => setStage('paste')}>
      이미 쓴 이력서 파일·글로 채우기
    </button>
  )

  const fillFromPaste = (lines: PasteLine[]) => {
    setForm(pasteToForm(lines))
    setGen((g) => g + 1)
    setStage('form')
    if (ready) saver.touch()
    requestAnimationFrame(() => jump('contact'))
  }

  // 옛 버전·붙여 넣은 글처럼 우리 폼 모양이 아닌 글은 '그 밖의 내용'에 그대로 들어온다 — 한 번 눌러 칸으로 옮긴다.
  const leftover = stage === 'form' && hasLeftover(form)
  const splitLeftover = () => {
    setForm((f) => {
      const s = serialize(f)
      return parseSections(s.sections, s.contact, true)
    })
    setGen((g) => g + 1)
    if (ready) saver.touch()
  }

  return (
    <form onSubmit={submit} noValidate className="space-y-5" aria-label={mode === 'version' ? '새 버전 쓰기' : '이력서 글 적기'}>
      {showNotice && <EntryNotice consents={consents} value={optional} onChange={(k, on) => setOptional({ ...optional, [k]: on })} />}

      {leftover && (
        <div role="region" aria-label="칸에 못 넣은 글" className="flex flex-wrap items-center gap-3 border-l-2 border-(--color-navy) bg-(--color-band) px-4 py-3">
          <p className="min-w-0 flex-1 break-keep text-sm text-(--color-text)">
            칸에 나누지 못한 글이 &lsquo;그 밖의 내용&rsquo;에 들어 있어요. 회사·프로젝트·연락처 칸으로 옮길까요? 글자는 그대로이고, 저장 전에 고칠 수 있어요.
          </p>
          <button type="button" className={pillLine} onClick={splitLeftover}>
            칸으로 나눠 넣기
          </button>
        </div>
      )}

      {offer && (
        <div role="region" aria-label="이어 쓸 글" className="space-y-2 border-l-2 border-(--color-navy) bg-(--color-band) px-4 py-3">
          <p className="break-keep text-sm text-(--color-text)">
            {offer.updated_at ? `${shortDate(offer.updated_at)} ` : ''}자동 저장해 둔 글이 있어요.
            {mode === 'version' && offer.base_seq != null && baseSeq != null && offer.base_seq !== baseSeq && ` v${offer.base_seq} 글에서 쓰던 것이에요 — 이어 쓰면 v${baseSeq + 1}로 저장돼요.`}
            {prefill && ' 이어 써도 방금 더한 프로젝트 블록은 같이 들어가요.'}
            {factSections && ' 이어 쓰기를 선택하면 자동 저장한 글로 바뀌어요. 위의 답을 직접 옮겨 주세요.'}
          </p>
          <div className="flex flex-wrap gap-3">
            <button type="button" className={pillLine} onClick={() => resumeDraft(offer)}>
              이어 쓰기
            </button>
            <button type="button" className={pillLine} onClick={() => discardDraft(offer)}>
              버리기
            </button>
          </div>
        </div>
      )}

      {stage === 'paste' ? (
        <PasteSplit
          file={importFile}
          title={mode === 'new' ? title : undefined}
          onTitle={mode === 'new' ? setTitle : undefined}
          busy={busy}
          replacing={filledBefore}
          onCancel={importFile && onCancel ? onCancel : () => setStage('form')}
          onFill={fillFromPaste}
          onSaveAsIs={(lines) => void save(base, pastedSections(lines))}
        />
      ) : (
        <div className="grid gap-8 lg:grid-cols-[9rem_minmax(0,1fr)_17rem]">
          <nav aria-label="이력서 칸" className="hidden lg:block">
            <div className="sticky top-4 space-y-4">
              <p className="text-[13px] font-medium text-[#474747]">목차</p>
              <ul className="space-y-0.5">
                {SECTION_ORDER.map((s) => (
                  <li key={s}>
                    <a
                      href={`#${sectionId(uid, s)}`}
                      aria-current={current === s ? 'location' : undefined}
                      onClick={(e) => {
                        e.preventDefault()
                        jump(s)
                      }}
                      className={`flex items-baseline justify-between gap-2 border-l-2 py-1.5 pl-2 text-sm ${current === s ? 'border-(--color-navy) font-bold text-(--color-navy)' : 'border-transparent text-(--color-text) hover:underline'}`}
                    >
                      {FORM_SECTION_LABEL[s]}
                      <span className="text-[12px] font-normal text-(--color-muted)">{sectionState(form, s)}</span>
                    </a>
                  </li>
                ))}
              </ul>
              <div className="space-y-1 border-t border-(--color-border-soft) pt-3">
                <p className={hintText}>이미 쓴 이력서가 있으면 파일(PDF·워드·한글)을 올리거나 붙여넣어 칸을 채울 수 있어요.</p>
                {pasteLink}
              </div>
            </div>
          </nav>

          <div className="min-w-0 space-y-8" key={gen} onFocus={trackSection}>
            <div ref={topRef} tabIndex={-1} className="space-y-2 outline-none empty:hidden">
              {showSummary && tried && check.summary.length > 0 && (
                <div role="alert" className="space-y-1 border-l-2 border-[#c0392b] pl-4">
                  <p className="text-sm font-bold text-[#c0392b]">저장하기 전에 {check.summary.length}곳을 고쳐 주세요</p>
                  <ul className="space-y-0.5">
                    {check.summary.map((s) => (
                      <li key={s.id + s.text}>
                        <a
                          href={`#${s.id}`}
                          className={`${alertText} underline underline-offset-2`}
                          onClick={(e) => {
                            e.preventDefault()
                            focus(s.id)
                          }}
                        >
                          {s.text}
                        </a>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {error && (
                <p role="alert" className={alertText}>
                  {error}
                </p>
              )}
              {conflict && (
                <div role="alert" className="space-y-2 border-l-2 border-[#c0392b] pl-4">
                  <p className={alertText}>다른 창에서 이미 새 버전을 저장했어요. 지금 적은 글은 이 화면에 그대로 있어요.</p>
                  <button type="button" disabled={busy} onClick={() => void save(base, lastPaste.current ?? undefined)} className={pillLine}>
                    내 글을 그 다음 버전으로 저장
                  </button>
                </div>
              )}
            </div>

            {mode === 'new' ? (
              <TextField
                id={`${uid}-title`}
                label="이력서 이름"
                required
                value={title}
                onChange={(v) => {
                  setTitle(v)
                  if (ready) saver.touch()
                }}
                errs={errs}
                placeholder="백엔드 · 결제·정산"
                maxLength={TITLE_MAX}
              />
            ) : (
              <p className="break-keep text-sm text-(--color-muted)">
                <span className="font-medium text-(--color-text)">{fixedTitle}</span>
                {mode === 'version' && baseSeq != null ? ` · v${baseSeq} 글에서 시작해요. 저장하면 v${baseSeq + 1}이 만들어지고 v${baseSeq}은 그대로 남아요.` : ' · 글을 처음 적어요.'}
              </p>
            )}
            {mode === 'new' && <p className={`-mt-6 ${hintText}`}>목록에서 구분하는 이름이에요. AI에 보내지 않아요.</p>}
            <div className="lg:hidden">{pasteLink}</div>

            <ContactSection {...props} />
            <IntroSection {...props} />
            <CareerSection {...props} needOne={tried ? check.needOne : ''} />
            <ProjectSection {...props} />
            <SkillSection {...props} />
            <EduSection {...props} />

            {/* 폰: 'AI가 읽는 글 보기' — 다섯 칸이 저장될 모양 그대로. */}
            <div className="space-y-3 border-t border-(--color-border-soft) pt-4 lg:hidden">
              <p id={`${uid}-total`} className={`text-sm font-medium tabular-nums ${over ? 'text-[#c0392b]' : 'text-(--color-text)'}`}>
                다섯 칸 합계 {total.toLocaleString()} / {BODY_MAX.toLocaleString()}자
              </p>
              <p className={hintText}>{meterText}</p>
              <button type="button" aria-expanded={previewOpen} className="text-sm font-medium text-(--color-navy) underline underline-offset-2" onClick={() => setPreviewOpen(!previewOpen)}>
                {previewOpen ? 'AI가 읽는 글 닫기' : 'AI가 읽는 글 보기'}
              </button>
              {previewOpen && (
                <div className="space-y-3 rounded-lg border border-[#8f8f8f] px-3 py-3">
                  {SECTION_KEYS.map((k) => (
                    <div key={k}>
                      <p className="text-[13px] font-medium text-[#474747]">{SECTION_LABEL[k]}</p>
                      <pre className="mt-1 font-sans text-[13px] leading-5 break-words whitespace-pre-wrap text-(--color-text)">{body.sections[k] || '비어 있음'}</pre>
                    </div>
                  ))}
                  <p className={hintText}>연락처와 이력서 이름은 AI에 보내지 않아요.</p>
                </div>
              )}
              {autoLine}
              <p className={hintText}>{saveNote} 파일은 받지 않아요.</p>
              {aiCheck}
            </div>
          </div>

          <aside aria-label="AI가 읽는 글" className="hidden lg:block">
            <div className="sticky top-4 max-h-[calc(100vh-2rem)] space-y-4 overflow-y-auto rounded-lg border border-[#8f8f8f] px-4 py-4">
              <div className="flex items-baseline justify-between gap-2">
                <p className="text-sm font-bold text-(--color-text)">AI가 읽는 글</p>
                <p className="text-[12px] text-(--color-muted)">지금 칸: {FORM_SECTION_LABEL[current]}</p>
              </div>
              {current === 'contact' ? (
                <p className={hintText}>연락처는 AI에 보내지 않아요. 지원서에 붙일 때만 써요.</p>
              ) : (
                <pre className="max-h-64 overflow-y-auto font-sans text-[13px] leading-5 break-words whitespace-pre-wrap text-(--color-text)">
                  {body.sections[current] || '아직 비어 있어요.'}
                </pre>
              )}
              <p className={hintText}>칸에 적은 것이 이 모양의 글로 저장되고, AI 점검도 이 글을 읽어요. 연락처와 이력서 이름은 보내지 않아요.</p>
              <div className="space-y-1.5 border-t border-(--color-border-soft) pt-3">
                <p className={`text-sm font-medium tabular-nums ${over ? 'text-[#c0392b]' : 'text-(--color-text)'}`}>
                  다섯 칸 합계 {total.toLocaleString()} / {BODY_MAX.toLocaleString()}자
                </p>
                <div aria-hidden className="h-1.5 overflow-hidden rounded-full bg-[#e9ecef]">
                  <div className={`h-full ${over ? 'bg-[#c0392b]' : 'bg-(--color-navy)'}`} style={{ width: `${Math.min(100, (total / BODY_MAX) * 100)}%` }} />
                </div>
                <p className="text-[13px] text-(--color-muted)">
                  {reviewable ? '✓ ' : ''}
                  {meterText}
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="submit" disabled={busy} className={pillFill}>
                  {busy ? '저장 중…' : '저장'}
                </button>
                {onCancel && (
                  <button
                    type="button"
                    onClick={() => {
                      void saver.flush()
                      onCancel()
                    }}
                    className={pillLine}
                  >
                    취소
                  </button>
                )}
              </div>
              {autoLine}
              <p className={hintText}>{saveNote} 파일은 받지 않아요.</p>
              {aiCheck}
            </div>
          </aside>

          {/* 폰: 아래 고정 막대 — 글자 수 · 점검 가능 · 저장. */}
          <div className="sticky bottom-0 z-10 -mx-4 flex items-center justify-between gap-3 border-t border-(--color-border-soft) bg-white px-4 py-2 lg:hidden">
            <p className={`text-sm font-medium tabular-nums ${over ? 'text-[#c0392b]' : 'text-(--color-text)'}`}>
              {total.toLocaleString()}자 · {over ? '한도 넘음' : reviewable ? '점검 가능' : `${REVIEW_MIN}자부터 점검`}
            </p>
            <div className="flex gap-2">
              {onCancel && (
                <button
                  type="button"
                  onClick={() => {
                    void saver.flush()
                    onCancel()
                  }}
                  className={mutedLink}
                >
                  취소
                </button>
              )}
              <button type="submit" disabled={busy} className={pillFill}>
                {busy ? '저장 중…' : '저장'}
              </button>
            </div>
          </div>
        </div>
      )}
      {stage === 'paste' && (error || conflict) && (
        <div role="alert" className="space-y-2">
          {error && <p className={alertText}>{error}</p>}
          {conflict && (
            <>
              <p className={alertText}>다른 창에서 이미 새 버전을 저장했어요.</p>
              <button type="button" disabled={busy} onClick={() => void save(base, lastPaste.current ?? undefined)} className={pillLine}>
                내 글을 그 다음 버전으로 저장
              </button>
            </>
          )}
        </div>
      )}
    </form>
  )
}
