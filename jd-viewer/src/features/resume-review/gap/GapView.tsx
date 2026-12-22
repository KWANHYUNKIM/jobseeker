import { HiringSteps } from './Preparation'
import { InterviewPrep } from './Interview'
import { VerdictCard } from './Verdict'
import { PeerCard } from './Peers'
import { AppliedBar } from './Applied'
import { Fragment, useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { navigate } from '../../../utils/navigation'
import { alertText, field, pillFill, pillLine } from '../components/styles'
import {
  gapApi,
  type CompanyHit,
  type CompanySkill,
  type CompanyView,
  type DropReason,
  type GapIdea,
  type GapApplication,
  type GapIdeas,
  type GapLine,
  type GapMark,
  type GapTargetRow,
  type GapView,
  type IdeaReason,
  type IdeaVerdict,
  type ItemKind,
  type LearnItem,
  type MarkStatus,
  type RoleSkill,
  type RoleView,
} from './api'
import {
  ANSWER_NOTE,
  BLANK_NOTE,
  BLOCK_HEAD,
  cleanAnswer,
  COMPOSED_HEAD,
  composeSentence,
  GUIDE_ITEM,
  heroGuideText,
  INSERT_LABEL,
  josa,
  lineMark,
  lineSections,
  MODEL_HEAD,
  NEAR_NOTE,
  NO_NEAR,
  openByDefault,
  REWRITE_HEAD,
  SECTION_HEAD,
  SOFT_STEP_LABEL,
  STUDY_STEP_LABEL,
  WEEK_HEAD,
  WEEK_LABEL,
  WEEK_SUB,
  weekPlan,
  type WeekItem,
  ALL_ROLE_LABEL,
  ALREADY,
  asOfText,
  buildId,
  CAREERS,
  coldText,
  COMPANY_COMPARED,
  COMPANY_TITLE,
  companyCountText,
  companyLineText,
  companyOverview,
  companySkillLine,
  companySummary,
  COND_NOTE,
  DONE_HEAD,
  DONE_NOTE,
  DROP,
  EVIDENCE_NOTE,
  GUIDE_LABEL,
  IDEA_REASON_LABEL,
  isCurrent,
  KIND_LABEL,
  LEARN_DONE_NOTE,
  lineDetail,
  lineLabel,
  loadFailure,
  MARK_LABEL,
  markErrorText,
  marketText,
  markOf,
  nextMark,
  nextOf,
  NO_MATERIAL,
  PLAN_HEAD,
  planOf,
  planOfRole,
  projectMark,
  REASON_LABEL,
  ROLE_TITLE,
  roleChipText,
  roleCountText,
  roleOverview,
  roleReqText,
  ROLES,
  roleShortText,
  roleSummary,
  saveMarkFlow,
  sectionName,
  skillLine,
  statusLabel,
  STEP_LABEL,
  targetOf,
  TEMPLATE_LABEL,
  VIEW_TITLE,
  WRITE_ITEM,
  gapParam,
  type BuildItem,
  type BuildStep,
  type GapTarget,
  type Insert,
  type LearnStep,
  type Plan,
  type PlanStep,
  type WriteStep,
} from './utils'

const ROLE_COMPARED = '모집 중 공고의 기술 칩과 자격요건·우대 줄을 셌어요. 합격을 뜻하지 않아요.'
const IDEA_WAIT_STEP = 'AI 초안을 만드는 중이에요. 그동안 이 틀로 시작해도 돼요.'

// ── 모양(시안 A 의 gap.css 를 옮긴 것) ─────────────────────────────
const card = 'rounded-xl border border-(--color-border) bg-white'
const chip = 'inline-flex h-6 items-center whitespace-nowrap rounded-xl border border-(--color-border) bg-(--color-band) px-2 text-xs font-medium text-[#474747]'
const chipNavy = 'inline-flex h-6 items-center whitespace-nowrap rounded-xl border border-[#d5d3ea] bg-[#f0eff8] px-2 text-xs font-medium text-(--color-navy)'
const chipAi = `${chip} border-dashed`
/** 조용한 글자 단추 — 폰에서도 44px 높이(누르기 쉬움), 넓은 화면은 글자 높이. */
const quiet = 'inline-flex min-h-11 items-center text-[13px] text-(--color-muted) underline underline-offset-2 hover:text-(--color-text) disabled:no-underline sm:min-h-0'
const quietOn = 'inline-flex min-h-11 items-center text-[13px] font-bold text-(--color-navy) underline underline-offset-2 sm:min-h-0'
const small = 'inline-flex h-11 items-center rounded-[18px] border border-[#d8d8d8] bg-white px-3 text-[13px] text-(--color-text) hover:border-(--color-hover-line) disabled:text-(--color-muted) sm:h-8'
const cap = 'break-keep text-[13px] leading-normal text-(--color-muted)'
const h2 = 'text-lg font-bold leading-snug text-(--color-text)'
const h3 = 'text-base font-bold leading-snug text-(--color-text)'
const summaryCls = 'flex min-h-11 cursor-pointer list-none items-center gap-1 [&::-webkit-details-marker]:hidden'

export type MarkFn = (lineHash: string, lineKind: GapLine['kind'], itemKind: ItemKind, itemRef: string, status: MarkStatus, extra?: { reason?: DropReason; evidence_url?: string | null; note?: string | null }) => Promise<boolean>
type GradeFn = (ideaId: string, verdict: IdeaVerdict | null, reason?: IdeaReason) => void
type InsertFn = (ins: Insert, lineHash: string, ref: string) => void

type Ctx = {
  lines: GapLine[]
  marks: GapMark[]
  busy: boolean
  ideasLabel: string
  ideasWaiting: boolean
  /** 직무 화면 — 줄 대신 '기술'로 센다. */
  role: boolean
  onMark: MarkFn
  onInsert: InsertFn
  onLink: (ref: string) => void
  onGrade: GradeFn
  /** 줄 길잡이의 '경험이 없다면' 칸에 보일 프로젝트(AI 초안·틀) — 그 줄을 덮는 것만. */
  builds?: BuildItem[]
}

const noop = () => {}

function Caret() {
  return (
    <span aria-hidden="true" className="inline-block w-3.5 text-(--color-muted) group-open:rotate-90 motion-safe:transition-transform">
      ▸
    </span>
  )
}

/** 줄 기호 — 모양이 다 달라(채운 ✓ · △ · 빈 ○ · 점선 ?) 색 없이도 읽힌다. 글자는 옆에 따로 있다. */
export function Glyph({ l }: { l: Pick<GapLine, 'status' | 'evidenceOnly'> }) {
  const base = 'inline-grid h-[22px] w-[22px] flex-none place-items-center rounded-full text-[13px] font-bold leading-none'
  if (l.evidenceOnly)
    return (
      <span aria-hidden="true" className={`${base} border border-[#e8c9b5] bg-[#fdf4ee] text-(--color-amber-400)`}>
        △
      </span>
    )
  if (l.status === 'met')
    return (
      <span aria-hidden="true" className={`${base} bg-(--color-navy) text-white`}>
        ✓
      </span>
    )
  if (l.status === 'unknown')
    return (
      <span aria-hidden="true" className={`${base} border-[1.5px] border-dashed border-(--color-muted) text-(--color-muted)`}>
        ?
      </span>
    )
  return <span aria-hidden="true" className={`${base} border-[1.5px] border-(--color-text)`} />
}

function countChip(lines: GapLine[], role: boolean): string {
  if (role) return `기술 ${lines.length}개`
  const req = lines.filter((l) => l.kind === 'required').length
  const pref = lines.length - req
  return [req ? `자격요건 ${req}줄` : '', pref ? `우대 ${pref}줄` : ''].filter(Boolean).join(' · ')
}

function Quotes({ lines }: { lines: GapLine[] }) {
  return (
    <>
      {lines.map((l, i) => (
        <span key={l.hash}>
          {i > 0 && (i === lines.length - 1 ? '와 ' : ', ')}
          <q className="font-medium">{l.text}</q>
        </span>
      ))}
    </>
  )
}

// ── 단추 묶음: 상태 하나 + '안 할래요' ──────────────────────────────

function StatusButton({ status, busy, onSet }: { status: MarkStatus | null; busy: boolean; onSet: (s: MarkStatus) => void }) {
  if (status === 'done' || status === 'dropped') return null
  const n = nextMark(status)
  return (
    <button type="button" disabled={busy} className={pillLine} onClick={() => onSet(n.to)}>
      {n.label}
    </button>
  )
}

function DropLink({ busy, label = DROP, onDrop }: { busy: boolean; label?: string; onDrop: (r: DropReason) => void }) {
  const [asking, setAsking] = useState(false)
  return (
    <>
      <button type="button" disabled={busy} aria-expanded={asking} className={quiet} onClick={() => setAsking(!asking)}>
        {label}
      </button>
      {asking && (
        <div className="flex basis-full flex-wrap gap-2" role="group" aria-label="안 하는 이유">
          {(Object.keys(REASON_LABEL) as DropReason[]).map((r) => (
            <button
              key={r}
              type="button"
              disabled={busy}
              className={small}
              onClick={() => {
                setAsking(false)
                onDrop(r)
              }}
            >
              {REASON_LABEL[r]}
            </button>
          ))}
        </div>
      )}
    </>
  )
}

function StateCap({ status }: { status: MarkStatus | null }) {
  return <span className="ml-auto text-[13px] text-(--color-muted)">{MARK_LABEL[status ?? 'todo']}</span>
}

// ── 자료 한 줄 ──────────────────────────────────────────────

function Resource({ item, onLink }: { item: LearnItem; onLink: (ref: string) => void }) {
  const ext = item.links[0]
  const kind = `${KIND_LABEL[item.kind]}${item.via === 'stack' && item.company && (item.kind === 'guide' || item.kind === 'roles') ? ` · ${item.company} 공고에서` : ''}`
  const title = item.path ? (
    <a
      href={item.path}
      onClick={(e) => {
        if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return
        e.preventDefault()
        onLink(item.ref)
        navigate(item.path!)
      }}
      className="font-medium text-(--color-navy) underline underline-offset-2"
    >
      {item.title}
    </a>
  ) : ext ? (
    <a href={ext.url} target="_blank" rel="noopener noreferrer" onClick={() => onLink(item.ref)} className="font-medium text-(--color-navy) underline underline-offset-2">
      {item.title}
      <span aria-hidden="true"> ↗</span>
      <span className="sr-only"> (새 창)</span>
    </a>
  ) : (
    <strong className="font-medium">{item.title}</strong>
  )
  const check = item.check ? (item.kind === 'guide' ? `스스로 물어보기: ${item.check}` : item.kind === 'docs' ? `먼저 볼 곳: ${item.check}` : item.check) : ''
  return (
    <div className="mt-3 rounded-[10px] bg-(--color-band) px-3 py-2.5 text-sm">
      <p className="break-keep">
        <span className="mr-2 text-xs text-(--color-muted)">{kind}</span>
        {title}
      </p>
      {check && <p className={`${cap} mt-0.5`}>{check}</p>}
      {item.links.length > (item.path ? 0 : 1) && (
        <ul className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-[13px]">
          {item.links.slice(item.path ? 0 : 1).map((l) => (
            <li key={l.url}>
              <a href={l.url} target="_blank" rel="noopener noreferrer" onClick={() => onLink(item.ref)} className="text-(--color-navy) underline underline-offset-2">
                {l.title}
              </a>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

// ── 단계 카드 셋 ─────────────────────────────────────────────

function WriteBody({ step, ctx, primary }: { step: WriteStep; ctx: Ctx; primary: boolean }) {
  const stacks = [...new Set(step.lines.flatMap((l) => l.stacksMet))]
  const m = markOf(ctx.marks, step.lines[0].hash, 'line', WRITE_ITEM)
  const markAll = (s: MarkStatus, reason?: DropReason) => {
    for (const l of step.lines) void ctx.onMark(l.hash, l.kind, 'line', WRITE_ITEM, s, { reason })
  }
  return (
    <>
      <div className="flex flex-wrap items-center gap-1.5">
        <span className={chipNavy}>{STEP_LABEL.write}</span>
        <span className={chip}>{countChip(step.lines, ctx.role)}</span>
        <StateCap status={m?.status ?? null} />
      </div>
      <h3 className="mt-1.5 break-keep text-[17px] font-bold leading-snug text-(--color-text)">{stacks.length ? `${josa(stacks.join(', '), '으로', '로')} 한 일을 이력서에 한 줄 적기` : '한 일을 이력서에 한 줄 적기'}</h3>
      <p className="mt-2 break-keep text-sm leading-relaxed text-(--color-text)">
        공고의 <Quotes lines={step.lines} /> — {EVIDENCE_NOTE}
      </p>
      <div className="mt-3.5 flex flex-wrap items-center gap-x-3.5 gap-y-1">
        <button type="button" className={primary ? pillFill : pillLine} onClick={() => ctx.onInsert({ name: '', tech: stacks, link: null }, step.lines[0].hash, 'line')}>
          이력서에 적기
        </button>
        {m?.status === 'done' ? (
          <button type="button" disabled={ctx.busy} className={quiet} onClick={() => markAll('todo')}>
            적었다는 표시 되돌리기
          </button>
        ) : (
          <>
            <button type="button" disabled={ctx.busy} className={quiet} onClick={() => markAll('done')}>
              {ALREADY}
            </button>
            <DropLink busy={ctx.busy} onDrop={(r) => markAll('dropped', r)} />
          </>
        )}
      </div>
    </>
  )
}

function IdeaGrade({ idea, busy, onGrade }: { idea: Pick<GapIdea, 'id' | 'grade'>; busy: boolean; onGrade: GradeFn }) {
  const [asking, setAsking] = useState(false)
  const v = idea.grade?.verdict ?? null
  return (
    <div className="mt-1 flex flex-wrap items-center gap-x-2.5 text-[13px] text-(--color-muted)" role="group" aria-label="이 초안 판정">
      <span>이 초안은</span>
      <button type="button" disabled={busy} aria-pressed={v === 'good'} className={v === 'good' ? quietOn : quiet} onClick={() => onGrade(idea.id, v === 'good' ? null : 'good')}>
        쓸만해요
      </button>
      <button
        type="button"
        disabled={busy}
        aria-pressed={v === 'bad'}
        aria-expanded={asking}
        className={v === 'bad' ? quietOn : quiet}
        onClick={() => {
          if (v === 'bad') onGrade(idea.id, null)
          else setAsking(!asking)
        }}
      >
        별로예요
      </button>
      {v === 'bad' && idea.grade?.reason && <span>· {IDEA_REASON_LABEL[idea.grade.reason]}</span>}
      {asking && v !== 'bad' && (
        <div className="flex basis-full flex-wrap gap-2" role="group" aria-label="별로인 이유">
          {(Object.keys(IDEA_REASON_LABEL) as IdeaReason[]).map((r) => (
            <button
              key={r}
              type="button"
              disabled={busy}
              className={small}
              onClick={() => {
                setAsking(false)
                onGrade(idea.id, 'bad', r)
              }}
            >
              {IDEA_REASON_LABEL[r]}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

const itemLabel = (b: BuildItem, ideasLabel: string) => (b.kind === 'idea' ? ideasLabel : b.project.source === 'guide' ? GUIDE_LABEL : TEMPLATE_LABEL)

/** 끝냄 뒤 — 글 주소·메모와 '이력서에 넣기'(새 버전 쓰기 폼을 채워 연다, 저절로 저장하지 않는다). */
function BuildDone({ step, ctx, first, m }: { step: BuildStep; ctx: Ctx; first: GapLine; m: GapMark }) {
  const [url, setUrl] = useState(m.evidenceUrl ?? '')
  const [note, setNote] = useState(m.note ?? '')
  const [urlErr, setUrlErr] = useState('')
  const stacks = step.item.kind === 'idea' ? step.item.idea.stacks : step.item.project.stacks
  const save = async () => {
    const u = url.trim()
    if (u && !/^https?:\/\/[^\s<>"'@]{3,290}$/.test(u)) {
      setUrlErr('https:// 로 시작하는 블로그·GitHub 주소를 적어 주세요.')
      return
    }
    setUrlErr('')
    await ctx.onMark(first.hash, first.kind, 'project', step.id, 'done', { evidence_url: u || null, note: note.trim() || null })
  }
  return (
    <div className="mt-3 space-y-2 border-l-2 border-(--color-navy) pl-3 text-sm">
      <p className="break-keep text-(--color-text)">{DONE_NOTE}</p>
      <div className="grid gap-2 sm:grid-cols-2">
        <label className="block text-[13px] font-medium text-[#474747]">
          글 주소(블로그·GitHub, 선택)
          <input type="url" inputMode="url" value={url} onChange={(e) => setUrl(e.target.value)} maxLength={300} aria-invalid={!!urlErr} className={`${field} h-11 sm:h-9`} placeholder="https://" />
        </label>
        <label className="block text-[13px] font-medium text-[#474747]">
          메모(200자, 선택)
          <input type="text" value={note} onChange={(e) => setNote(e.target.value)} maxLength={200} className={`${field} h-11 sm:h-9`} />
        </label>
      </div>
      {urlErr && <p className={alertText}>{urlErr}</p>}
      <div className="flex flex-wrap items-center gap-x-3.5 gap-y-1">
        <button type="button" className={pillLine} onClick={() => ctx.onInsert({ name: step.title, tech: stacks, link: m.evidenceUrl }, first.hash, step.id)}>
          이력서에 넣기
        </button>
        <button type="button" disabled={ctx.busy} className={quiet} onClick={() => void save()}>
          주소·메모 저장
        </button>
        <button type="button" disabled={ctx.busy} className={quiet} onClick={() => void ctx.onMark(first.hash, first.kind, 'project', step.id, 'doing', { evidence_url: m.evidenceUrl, note: m.note })}>
          하는 중으로 되돌리기
        </button>
      </div>
    </div>
  )
}

function BuildBody({ step, ctx }: { step: BuildStep; ctx: Ctx }) {
  const it = step.item
  const covers = it.kind === 'idea' ? it.idea.covers : it.project.covers
  const first = ctx.lines.find((l) => l.hash === covers[0]) ?? step.covers[0]
  const m = projectMark(ctx.marks, covers, step.id)
  const build = it.kind === 'idea' ? it.idea.build : it.project.build
  const evidence = it.kind === 'idea' ? it.idea.evidence : []
  const doneWhen = it.kind === 'idea' ? it.idea.doneWhen : it.project.doneWhen
  const stacks = it.kind === 'idea' ? it.idea.stacks : it.project.stacks
  const size = it.kind === 'idea' && it.idea.sizeDays ? ` · 혼자 ${it.idea.sizeDays}일 크기` : ''
  const unit = ctx.role ? '기술' : '줄'
  const setStatus = (s: MarkStatus, reason?: DropReason) => void ctx.onMark(first.hash, first.kind, 'project', step.id, s, { reason, evidence_url: m?.evidenceUrl ?? null, note: m?.note ?? null })
  return (
    <>
      <div className="flex flex-wrap items-center gap-1.5">
        <span className={chipNavy}>
          {STEP_LABEL.build}
          {size}
        </span>
        <span className={chip}>{countChip(step.covers, ctx.role)}</span>
        <span className={it.kind === 'idea' ? chipAi : chip}>{itemLabel(it, ctx.ideasLabel)}</span>
        <StateCap status={m?.status ?? null} />
      </div>
      <h3 className="mt-1.5 break-keep text-[17px] font-bold leading-snug text-(--color-text)">{step.title}</h3>
      <p className="mt-2 break-keep text-sm leading-relaxed text-(--color-text)">
        {step.covers.length > 1 ? (
          <>
            프로젝트 하나로 <Quotes lines={step.covers} /> {step.covers.length === 2 ? '두' : step.covers.length} {unit}의 근거가 될 수 있어요.
          </>
        ) : (
          <>
            <Quotes lines={step.covers} /> {unit}의 근거가 될 수 있어요.
          </>
        )}
      </p>
      {ctx.ideasWaiting && it.kind === 'project' && <p className={`${cap} mt-1`}>{IDEA_WAIT_STEP}</p>}
      <details className="group mt-2.5">
        <summary className={`${summaryCls} text-sm font-medium text-(--color-text)`}>
          <Caret />
          만들 것 {build.length}
          {evidence.length > 0 && ' · 남길 증거'}
          {doneWhen && ' · 끝났다는 기준'}
        </summary>
        <ul className="list-disc space-y-0.5 pl-5 text-sm leading-relaxed text-(--color-text)">
          {build.map((b, i) => (
            <li key={i} className="break-keep">
              {b}
            </li>
          ))}
        </ul>
        {evidence.length > 0 && <p className={`${cap} mt-1.5`}>남길 증거: {evidence.join(' · ')}</p>}
        {doneWhen && <p className={`${cap} mt-1`}>끝났다는 기준: {doneWhen}</p>}
        {stacks.length > 0 && <p className={`${cap} mt-1`}>쓸 기술 {stacks.join(', ')}</p>}
      </details>
      {m?.status === 'done' ? (
        <BuildDone step={step} ctx={ctx} first={first} m={m} />
      ) : (
        <div className="mt-3 flex flex-wrap items-center gap-x-3.5 gap-y-1">
          <StatusButton status={m?.status ?? null} busy={ctx.busy} onSet={(s) => setStatus(s)} />
          {step.alts.length > 0 && (
            <details className="group">
              <summary className={`${summaryCls} ${quiet.replace('inline-flex ', '')}`}>
                다른 안 {step.alts.length}개({[...new Set(step.alts.map((a) => itemLabel(a, ctx.ideasLabel)))].join(' · ')})
              </summary>
              <ul className="mt-1 space-y-1 text-[13px] text-(--color-text)">
                {step.alts.map((a) => (
                  <li key={buildId(a)} className="break-keep">
                    <span className="text-(--color-muted)">{itemLabel(a, ctx.ideasLabel)} · </span>
                    {a.kind === 'idea' ? a.idea.title : a.project.title}
                  </li>
                ))}
              </ul>
            </details>
          )}
          <DropLink busy={ctx.busy} onDrop={(r) => setStatus('dropped', r)} />
        </div>
      )}
      {it.kind === 'idea' && <IdeaGrade idea={it.idea} busy={ctx.busy} onGrade={ctx.onGrade} />}
    </>
  )
}

function LearnBody({ step, ctx }: { step: LearnStep; ctx: Ctx }) {
  const l = step.line
  const m = markOf(ctx.marks, l.hash, 'learn', step.item.ref)
  const setStatus = (s: MarkStatus, reason?: DropReason) => void ctx.onMark(l.hash, l.kind, 'learn', step.item.ref, s, { reason })
  const name = l.stacksMissing.length ? l.stacksMissing.join(', ') : l.text
  return (
    <>
      <div className="flex flex-wrap items-center gap-1.5">
        <span className={chipNavy}>{STEP_LABEL.learn}</span>
        <span className={chip}>{countChip([l], ctx.role)}</span>
        <StateCap status={m?.status ?? null} />
      </div>
      <h3 className="mt-1.5 break-keep text-[17px] font-bold leading-snug text-(--color-text)">{name} 익히기</h3>
      {!ctx.role && (
        <p className="mt-2 break-keep text-sm leading-relaxed text-(--color-text)">
          {l.kind === 'preferred' ? '우대' : '자격요건'} <q className="font-medium">{l.text}</q> — {lineDetail(l)}
        </p>
      )}
      <Resource item={step.item} onLink={ctx.onLink} />
      {step.more.length > 0 && (
        <details className="group mt-2">
          <summary className={`${summaryCls} text-sm font-medium text-(--color-text)`}>
            <Caret />
            자료 {step.more.length}개 더
          </summary>
          {step.more.map((x) => (
            <Resource key={x.ref} item={x} onLink={ctx.onLink} />
          ))}
        </details>
      )}
      {m?.status === 'done' ? (
        <div className="mt-3 flex flex-wrap items-center gap-x-3.5 border-l-2 border-(--color-navy) pl-3 text-sm">
          <p className="break-keep text-(--color-text)">{LEARN_DONE_NOTE}</p>
          <button type="button" disabled={ctx.busy} className={quiet} onClick={() => setStatus('doing')}>
            하는 중으로 되돌리기
          </button>
        </div>
      ) : (
        <div className="mt-3 flex flex-wrap items-center gap-x-3.5 gap-y-1">
          <StatusButton status={m?.status ?? null} busy={ctx.busy} onSet={(s) => setStatus(s)} />
          <DropLink busy={ctx.busy} onDrop={(r) => setStatus('dropped', r)} />
        </div>
      )}
    </>
  )
}

function StepBody({ step, ctx, primary = false }: { step: PlanStep; ctx: Ctx; primary?: boolean }) {
  if (step.type === 'write') return <WriteBody step={step} ctx={ctx} primary={primary} />
  if (step.type === 'build') return <BuildBody step={step} ctx={ctx} />
  return <LearnBody step={step} ctx={ctx} />
}

/** 번호 달린 단계 카드(계획 안). 첫 카드만 채운 번호. */
function StepCard({ step, n, ctx }: { step: PlanStep; n: number; ctx: Ctx }) {
  return (
    <li id={`gap-step-${n}`} tabIndex={-1} aria-label={`${n}. ${STEP_LABEL[step.type]}`} className={`${card} grid scroll-mt-4 grid-cols-[30px_minmax(0,1fr)] gap-x-3 px-3.5 py-4 sm:grid-cols-[40px_minmax(0,1fr)] sm:gap-x-4 sm:px-[22px] sm:py-5`}>
      <span
        aria-hidden="true"
        className={`grid h-[30px] w-[30px] place-items-center rounded-full text-sm font-bold sm:h-9 sm:w-9 sm:text-base ${n === 1 ? 'bg-(--color-navy) text-white' : 'border-[1.5px] border-(--color-navy) bg-white text-(--color-navy)'}`}
      >
        {n}
      </span>
      <div className="min-w-0">
        <StepBody step={step} ctx={ctx} primary={step.type === 'write'} />
      </div>
    </li>
  )
}

// ── 줄 하나를 펼쳤을 때(B 의 '줄 밑에 열기') ─────────────────────────

function LineNext({ line, plan, next, ctx }: { line: GapLine; plan: Plan; next: PlanStep | null; ctx: Ctx }) {
  const n = plan.stepOf[line.hash]
  if (n)
    return (
      <p className="break-keep text-sm text-(--color-text)">
        {PLAN_HEAD} {n}번 카드에 있어요.{' '}
        <a href={`#gap-step-${n}`} className="text-(--color-navy) underline underline-offset-2" onClick={() => requestAnimationFrame(() => document.getElementById(`gap-step-${n}`)?.focus())}>
          {n}번으로
        </a>
      </p>
    )
  return (
    <div className="space-y-2">
      {line.status === 'missing' && !ctx.role && (
        <p className="flex flex-wrap items-center gap-x-2 break-keep text-[13px] text-(--color-text)">
          이미 했는데 안 적었다면
          <button type="button" className={quiet} onClick={() => ctx.onInsert({ name: '', tech: line.stacksMissing, link: null }, line.hash, 'line')}>
            이력서에 적기
          </button>
        </p>
      )}
      {next ? (
        <div className={`${card} px-4 py-3.5`}>
          <StepBody step={next} ctx={ctx} />
        </div>
      ) : (
        <p className={cap}>{NO_MATERIAL}</p>
      )}
    </div>
  )
}

const EV_SR = '근거 약함(기술 칸에만 보임)'

// ── 첫 화면: 한 문장 + 줄 상태 막대 ──────────────────────────────────

type StateKey = 'met' | 'ev' | 'missing' | 'unknown'
function stateKey(l: Pick<GapLine, 'status' | 'evidenceOnly'>): StateKey {
  return l.evidenceOnly ? 'ev' : l.status === 'met' ? 'met' : l.status === 'unknown' ? 'unknown' : 'missing'
}
const STATES: { key: StateKey; glyph: string; label: string; bar: CSSProperties }[] = [
  { key: 'met', glyph: '✓', label: '근거 있음', bar: { background: 'var(--color-navy)' } },
  { key: 'ev', glyph: '△', label: '근거 약함', bar: { background: '#e7a877' } },
  { key: 'missing', glyph: '○', label: '안 보임', bar: { background: '#d6d6e2' } },
  { key: 'unknown', glyph: '?', label: '확인 못함', bar: { background: 'repeating-linear-gradient(135deg,#d6d6e2 0 3px,#fff 3px 6px)' } },
]
const STATE_CHIP: Record<StateKey, string> = {
  met: 'border-[#d5d3ea] bg-[#f0eff8] text-(--color-navy)',
  ev: 'border-[#e8c9b5] bg-[#fdf4ee] text-[#a4521b]',
  missing: 'border-[#bdbdc9] bg-white text-(--color-text)',
  unknown: 'border-dashed border-(--color-muted) bg-white text-(--color-muted)',
}

/** 줄 상태 칩 — 색과 글자가 함께라 색 없이도 읽힌다. */
export function StateChip({ l }: { l: Pick<GapLine, 'status' | 'evidenceOnly'> & { type?: GapLine['type']; blocked?: boolean; strength?: GapLine['strength'] } }) {
  return <span className={`inline-flex h-6 items-center whitespace-nowrap rounded-xl border px-2 text-xs font-medium ${STATE_CHIP[stateKey(l)]}`}>{lineLabel(l)}</span>
}

/** 자격요건·우대마다 '근거 k/n' + 상태별로 나눈 막대. 줄이 몇 개든 한 줄로 읽힌다. */
function Strip({ lines }: { lines: GapLine[] }) {
  const rows = (['required', 'preferred'] as const).map((k) => ({ k, ls: lines.filter((l) => l.kind === k) })).filter((r) => r.ls.length)
  return (
    <div className="grid content-start gap-3">
      {rows.map(({ k, ls }) => {
        const name = k === 'required' ? '자격요건' : '우대'
        const parts = STATES.map((s) => ({ ...s, n: ls.filter((l) => stateKey(l) === s.key).length })).filter((s) => s.n)
        const met = ls.filter((l) => stateKey(l) === 'met').length
        return (
          <div key={k} role="img" aria-label={`${name} ${ls.length}줄: ${parts.map((s) => `${s.label} ${s.n}`).join(', ')}`}>
            <div className="flex items-baseline justify-between gap-2">
              <span className="text-[13px] font-bold text-[#474747]">{name}</span>
              <span className="text-[13px] tabular-nums text-(--color-muted)">
                근거 <b className="text-base text-(--color-navy)">{met}</b> / {ls.length}줄
              </span>
            </div>
            <div className="mt-1 flex h-2.5 gap-0.5 overflow-hidden rounded-full">
              {parts.map((s) => (
                <span key={s.key} style={{ ...s.bar, flexGrow: s.n }} />
              ))}
            </div>
          </div>
        )
      })}
      <ul aria-hidden="true" className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-(--color-muted)">
        {STATES.map((s) => (
          <li key={s.key} className="inline-flex items-center gap-1">
            <span className="inline-block h-2.5 w-2.5 rounded-sm" style={s.bar} />
            {s.glyph} {s.label}
          </li>
        ))}
      </ul>
    </div>
  )
}

function MyMarks({ marks, others, onOther }: { marks: GapMark[]; others: GapTargetRow[]; onOther?: (t: GapTarget) => void }) {
  const doing = marks.filter((m) => m.status === 'doing').length
  const done = marks.filter((m) => m.status === 'done').length
  const jobs = others.every((t) => t.kind === 'job')
  return (
    <section aria-labelledby="gap-mine" className={`${card} px-[18px] py-4`}>
      <h3 id="gap-mine" className={h3}>
        내 표시
      </h3>
      <p className={`${cap} mt-1.5`}>
        하는 중 {doing} · 끝냄 {done}
        {others.length > 0 && ` · 다른 ${jobs ? '공고' : '목표'} ${others.length}곳에도 표시가 있어요`}
      </p>
      {others.length > 0 && onOther && (
        <details className="group mt-1">
          <summary className={`${summaryCls} text-[13px] text-(--color-navy) underline underline-offset-2`}>모아 보기</summary>
          <ul className="space-y-0.5">
            {others.map((t) => {
              const to = targetOf(t)
              return (
                <li key={t.id}>
                  <button type="button" disabled={!to} onClick={() => to && onOther(to)} className="min-h-11 break-keep text-left text-[13px] text-(--color-text) underline underline-offset-2 sm:min-h-0">
                    {t.title || t.ref}
                    {t.closed && ' · 마감'}
                    <span className="text-(--color-muted)">
                      {' '}
                      — 하는 중 {t.doing} · 끝냄 {t.done}
                    </span>
                  </button>
                </li>
              )
            })}
          </ul>
        </details>
      )}
    </section>
  )
}

function DoneList({ plan, ctx }: { plan: Plan; ctx: Ctx }) {
  if (!plan.done.length) return null
  return (
    <details open className={`group ${card} mt-4 px-[18px] py-2`}>
      <summary className={`${summaryCls} ${h3}`}>
        <Caret />
        {DONE_HEAD} {plan.done.length}
      </summary>
      <ul className="divide-y divide-(--color-border-soft) pb-2">
        {plan.done.map((s) => (
          <li key={s.type === 'build' ? s.id : `${s.line.hash}:${s.item.ref}`} className="py-3">
            <StepBody step={s} ctx={ctx} />
          </li>
        ))}
      </ul>
    </details>
  )
}

// ── 줄 길잡이(대표 2026-12-09) — 자격요건·우대 줄이 화면의 뼈대 ─────────────────────────────

const buildCoversOf = (b: BuildItem) => (b.kind === 'idea' ? b.idea.covers : b.project.covers)

/** 이번 주 요약에서 줄로 — 그 줄을 펼치고 제목에 초점. */
/** 가운뎃점 뒤에서만 줄을 바꾼다 — 'Kuber/netes' 처럼 낱말 가운데나 '·글' 처럼 점으로 시작하는 줄이 생기지 않게. */
function Dots({ text }: { text: string }) {
  return (
    <>
      {text.split('·').map((part, i) => (
        <Fragment key={i}>
          {i > 0 && <>·<wbr /></>}
          {part}
        </Fragment>
      ))}
    </>
  )
}

function goLine(hash: string) {
  requestAnimationFrame(() => {
    const li = document.getElementById(`gap-line-${hash}`)
    const d = li?.querySelector('details')
    if (d) d.open = true
    li?.querySelector<HTMLElement>('summary')?.focus()
  })
}

function BlockHead({ children, ai }: { children: ReactNode; ai?: string }) {
  return (
    <h4 className="flex flex-wrap items-center gap-1.5 text-[13px] font-bold text-(--color-navy)">
      {children}
      {ai && <span className={chipAi}>{ai}</span>}
    </h4>
  )
}

function MyLine({ q, hits = [] }: { q: { section: string; text: string }; hits?: string[] }) {
  return (
    <p className="mt-1.5 break-keep border-l-2 border-(--color-navy) pl-2 text-[13px] leading-relaxed text-[#474747]">
      <span className="mr-1 text-(--color-muted)">내 이력서{sectionName(q.section) && ` · ${sectionName(q.section)}`} —</span>
      {q.text}
      {hits.length > 0 && <span className="block text-(--color-muted)">겹친 것: {hits.join(' · ')}</span>}
    </p>
  )
}

function Ask({ id, q, hint, value, onChange, ai }: { id: string; q: string; hint: string; value: string; onChange: (v: string) => void; ai?: string }) {
  return (
    <label htmlFor={id} className="block">
      <span className="flex flex-wrap items-center gap-1.5 break-keep text-[13px] font-medium text-[#474747]">
        {q}
        {ai && <span className={chipAi}>{ai}</span>}
      </span>
      <input id={id} type="text" value={value} maxLength={120} placeholder={hint} onChange={(e) => onChange(e.target.value)} className={`${field} h-11 sm:h-9`} />
    </label>
  )
}

/** 줄 하나를 펼쳤을 때 — 필요한 것 · 내 경험에서 끄집어내기 · 이력서에 쓰는 법 · 경험이 없다면(접힘) + 줄 표시. */
function GuideBody({ l, ctx }: { l: GapLine; ctx: Ctx }) {
  const g = l.guide!
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const ai = g.ai
  const set = (k: string) => (v: string) => setAnswers((a) => ({ ...a, [k]: v }))
  const extra = (ai?.questions ?? []).map((_, i) => answers[`ai${i}`] ?? '')
  const sentence = composeSentence(g, answers, extra)
  const answered = Object.values(answers).some((a) => cleanAnswer(a))
  const m = lineMark(ctx.marks, l.hash)
  const setStatus = (s: MarkStatus, reason?: DropReason) => void ctx.onMark(l.hash, l.kind, 'line', GUIDE_ITEM, s, { reason })
  const builds = (ctx.builds ?? []).filter((b) => buildCoversOf(b).includes(l.hash) && !(b.kind === 'idea' && b.idea.grade?.verdict === 'bad')).slice(0, 2)
  const labels = g.study.soft ? SOFT_STEP_LABEL : STUDY_STEP_LABEL
  const nStudy = g.study.steps.length + (ai?.study.length ?? 0)
  const qid = (k: string) => `gap-q-${l.hash}-${k}`
  return (
    <div className="mb-4 space-y-4 rounded-xl bg-[#f7f7fb] p-4 text-sm sm:ml-[34px]">
      <section>
        <BlockHead>{BLOCK_HEAD.need}</BlockHead>
        <p className="mt-1 break-keep leading-relaxed text-(--color-text)">{g.need}</p>
      </section>

      {(g.near.length > 0 || g.questions.length > 0) && (
        <details open={answered} className="group/draw rounded-[10px] border border-(--color-border-soft) bg-white px-3 py-1">
          <summary className={`${summaryCls} flex-wrap py-1 text-[13px] font-bold text-(--color-navy)`}>
            <span aria-hidden="true" className="inline-block w-3.5 text-(--color-muted) group-open/draw:rotate-90 motion-safe:transition-transform">
              ▸
            </span>
            <h4>{BLOCK_HEAD.draw}</h4>
            <span className="basis-full pl-[18px] font-normal text-(--color-muted) sm:basis-auto sm:pl-0">
              <span className="hidden sm:inline"> · </span>질문 {g.questions.length + (ai?.questions.length ?? 0)}개에 답하면 아래 문장이 바뀌어요
            </span>
          </summary>
          <div className="pb-3">
          <p className={`${cap} mt-0.5`}>{g.near.length ? NEAR_NOTE : NO_NEAR}</p>
          {g.near.map((n) => (
            <MyLine key={n.text} q={n} hits={n.hits} />
          ))}
          <div className="mt-2.5 grid gap-2.5">
            {g.questions.map((q) => (
              <Ask key={q.id} id={qid(q.id)} q={q.q} hint={q.hint} value={answers[q.id] ?? ''} onChange={set(q.id)} />
            ))}
            {ai?.questions.map((q, i) => <Ask key={`ai${i}`} id={qid(`ai${i}`)} q={q} hint="" value={answers[`ai${i}`] ?? ''} onChange={set(`ai${i}`)} ai={ai.label} />)}
          </div>
          <p className={`${cap} mt-1.5`}>{ANSWER_NOTE}</p>
          </div>
        </details>
      )}

      {g.write && !l.blocked && (
        <section>
          <BlockHead>{BLOCK_HEAD.write}</BlockHead>
          <p className={`${cap} mt-0.5`}>{answered ? COMPOSED_HEAD : g.write.from ? REWRITE_HEAD : MODEL_HEAD}</p>
          {g.write.from && !answered && <MyLine q={g.write.from} />}
          <p aria-live="polite" className="mt-1.5 break-keep rounded-[10px] border border-[#d5d3ea] bg-white px-3 py-2.5 font-medium leading-relaxed text-(--color-text)">
            {sentence}
          </p>
          {ai?.sentence && (
            <p className="mt-1.5 break-keep text-[13px] leading-relaxed text-(--color-text)">
              <span className={`${chipAi} mr-1.5`}>{ai.label}</span>
              {ai.sentence}
            </p>
          )}
          <p className={`${cap} mt-1`}>{BLANK_NOTE}</p>
          <div className="mt-2 flex flex-wrap items-center gap-x-3.5 gap-y-1">
            <button type="button" className={pillLine} onClick={() => ctx.onInsert({ name: '', tech: g.write!.stacks, link: null, line: sentence, from: g.write!.from?.text ?? null }, l.hash, 'line')}>
              {INSERT_LABEL}
            </button>
          </div>
        </section>
      )}

      {(nStudy > 0 || builds.length > 0) && (
        <details className="group/study" open={l.blocked}>
          <summary className={`${summaryCls} text-[13px] font-bold text-(--color-navy)`}>
            <span aria-hidden="true" className="inline-block w-3.5 text-(--color-muted) group-open/study:rotate-90 motion-safe:transition-transform">
              ▸
            </span>
            {BLOCK_HEAD.study}
            <span className="font-normal text-(--color-muted)">
              {' '}
              · {g.study.soft ? '보여 주는 법' : '공부 순서'} {g.study.steps.length}걸음{builds.length ? ` · 프로젝트 ${builds.length}` : ''}
            </span>
          </summary>
          <ol className="mt-1 space-y-2">
            {g.study.steps.map((s, i) => (
              <li key={`${s.kind}-${i}`} className="grid grid-cols-[auto_minmax(0,1fr)] items-start gap-x-2">
                <span className={chip}>{labels[s.kind]}</span>
                <span className="break-keep leading-relaxed text-(--color-text)">
                  {s.path ? (
                    <a
                      href={s.path}
                      onClick={(e) => {
                        if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return
                        e.preventDefault()
                        ctx.onLink(s.ref)
                        navigate(s.path!)
                      }}
                      className="text-(--color-navy) underline underline-offset-2"
                    >
                      {s.text}
                    </a>
                  ) : (
                    s.text
                  )}
                  {s.links.length > 0 && (
                    <span className="mt-0.5 flex flex-wrap gap-x-3 text-[13px]">
                      {s.links.map((x) => (
                        <a key={x.url} href={x.url} target="_blank" rel="noopener noreferrer" onClick={() => ctx.onLink(s.ref || 'docs')} className="text-(--color-navy) underline underline-offset-2">
                          {x.title}
                          <span aria-hidden="true"> ↗</span>
                          <span className="sr-only"> (새 창)</span>
                        </a>
                      ))}
                    </span>
                  )}
                </span>
              </li>
            ))}
          </ol>
          {ai && ai.study.length > 0 && (
            <div className="mt-2.5">
              <span className={chipAi}>{ai.label}</span>
              <ol className="mt-1 list-decimal space-y-0.5 pl-5 leading-relaxed text-(--color-text)">
                {ai.study.map((s, i) => (
                  <li key={i} className="break-keep">
                    {s}
                  </li>
                ))}
              </ol>
            </div>
          )}
          {builds.map((b) => (
            <div key={buildId(b)} className="mt-2.5 rounded-[10px] bg-(--color-band) px-3 py-2.5">
              <p className="break-keep">
                <span className="mr-2 text-xs text-(--color-muted)">근거가 될 프로젝트 · {itemLabel(b, ctx.ideasLabel)}</span>
                <strong className="font-medium">{b.kind === 'idea' ? b.idea.title : b.project.title}</strong>
              </p>
              <ul className="mt-1 list-disc space-y-0.5 pl-5 text-[13px] leading-relaxed text-(--color-text)">
                {(b.kind === 'idea' ? b.idea.build : b.project.build).map((x, i) => (
                  <li key={i} className="break-keep">
                    {x}
                  </li>
                ))}
              </ul>
              <p className={`${cap} mt-1`}>끝났다는 기준: {b.kind === 'idea' ? b.idea.doneWhen : b.project.doneWhen}</p>
              {b.kind === 'idea' && <IdeaGrade idea={b.idea} busy={ctx.busy} onGrade={ctx.onGrade} />}
            </div>
          ))}
        </details>
      )}

      {ai && <IdeaGrade idea={ai} busy={ctx.busy} onGrade={ctx.onGrade} />}

      <div className="flex flex-wrap items-center gap-x-3.5 gap-y-1 border-t border-(--color-border-soft) pt-3">
        <span className="text-[13px] text-(--color-muted)">이 줄 · {MARK_LABEL[m?.status ?? 'todo']}</span>
        {m?.status === 'done' || m?.status === 'dropped' ? (
          <button type="button" disabled={ctx.busy} className={quiet} onClick={() => setStatus('todo')}>
            할 것으로 되돌리기
          </button>
        ) : (
          <>
            <StatusButton status={m?.status ?? null} busy={ctx.busy} onSet={(s) => setStatus(s)} />
            <DropLink busy={ctx.busy} onDrop={(r) => setStatus('dropped', r)} />
          </>
        )}
      </div>
    </div>
  )
}

/** 자격요건·우대 줄 한 줄 — 할 일이 있는 첫 줄만 펼친 채, 나머지는 '필요한 것' 한 줄만 보이고 접는다. ✓ 는 증명하는 내 이력서 줄을 바로 보인다. */
function GuideRow({ l, ctx, note = '', open = false, repeat = false }: { l: GapLine; ctx: Ctx; note?: string; open?: boolean; repeat?: boolean }) {
  const m = lineMark(ctx.marks, l.hash)
  const head = (
    <>
      <Glyph l={l} />
      <span className="min-w-0 break-keep text-[15px] font-medium leading-normal text-(--color-text)">
        <span className="sr-only">{l.evidenceOnly ? EV_SR : statusLabel(l.status)}: </span>
        {l.text}
        {l.gist && !l.guide?.need.startsWith(l.gist) && <span className="block text-[13px] font-normal text-(--color-navy)">{l.gist}</span>}
        {note && <span className="block text-[13px] font-normal tabular-nums text-(--color-muted)">{note}</span>}
        {l.market && <span className="block text-[13px] font-normal tabular-nums text-(--color-muted)">{marketText(l.market)}</span>}
        {l.guide && !(l.status === 'met' && !l.evidenceOnly) && <span className="mt-0.5 line-clamp-1 block text-[13px] font-normal text-(--color-muted) group-open:hidden"><Dots text={l.guide.need} /></span>}
      </span>
      <span className="col-start-3 flex flex-wrap gap-1 sm:col-start-auto sm:justify-end">
        <StateChip l={l} />
        {m && <span className={chip}>{MARK_LABEL[m.status]}</span>}
      </span>
    </>
  )
  const met = l.status === 'met' && !l.evidenceOnly
  if (met || !l.guide)
    return (
      <li id={`gap-line-${l.hash}`} className="scroll-mt-4 border-t border-(--color-border-soft) first:border-t-0">
        {met && l.quote && (
          <details className="group/m sm:hidden">
            <summary className="grid cursor-pointer list-none grid-cols-[14px_22px_minmax(0,1fr)_auto] items-start gap-x-3 py-3">
              <span aria-hidden="true" className="text-(--color-muted) group-open/m:rotate-90 motion-safe:transition-transform">▸</span>
              <Glyph l={l} />
              <span className="min-w-0 break-keep text-[15px] font-medium leading-normal text-(--color-text) [overflow-wrap:break-word]">
                <Dots text={l.text} />
              </span>
              <StateChip l={l} />
            </summary>
            <div className="pb-3 pl-[52px]"><MyLine q={l.quote} /></div>
          </details>
        )}
        <div className={`grid grid-cols-[14px_22px_minmax(0,1fr)] items-start gap-x-3 gap-y-0.5 py-3 sm:grid-cols-[14px_22px_minmax(0,1fr)_auto] ${met && l.quote ? 'max-sm:hidden' : ''}`}>
          <span aria-hidden="true" />
          {head}
          <div className="col-start-3 sm:col-end-5">
            {met && l.quote ? (
              repeat ? (
                <>
                  <p className={`${cap} max-sm:hidden`}>↑ 위와 같은 경력 문장이 근거예요</p>
                  <details className="sm:hidden">
                    <summary className={`${cap} min-h-8 cursor-pointer underline underline-offset-4`}>근거 문장 보기</summary>
                    <MyLine q={l.quote} />
                  </details>
                </>
              ) : (
                <>
                  <div className="max-sm:hidden"><MyLine q={l.quote} /></div>
                  <details className="sm:hidden">
                    <summary className={`${cap} min-h-8 cursor-pointer underline underline-offset-4`}>근거 문장 보기</summary>
                    <MyLine q={l.quote} />
                  </details>
                </>
              )
            ) : <p className={cap}>{met ? '이력서에 비슷한 줄이 있어요' : lineDetail(l)}</p>}
            {met && <p className="mt-1 text-[13px] font-medium text-(--color-navy) max-sm:hidden">이미 근거가 있어요</p>}
          </div>
        </div>
      </li>
    )
  return (
    <li id={`gap-line-${l.hash}`} className="scroll-mt-4 border-t border-(--color-border-soft) first:border-t-0">
      <details open={open} className="group">
        <summary className="grid min-h-11 cursor-pointer list-none grid-cols-[14px_22px_minmax(0,1fr)] items-start gap-x-3 gap-y-0.5 py-3 hover:bg-(--color-hover-bg) sm:grid-cols-[14px_22px_minmax(0,1fr)_auto] [&::-webkit-details-marker]:hidden">
          <span className="pt-0.5">
            <Caret />
          </span>
          {head}
        </summary>
        <GuideBody l={l} ctx={ctx} />
      </details>
    </li>
  )
}

function sectionCountText(ls: GapLine[]): string {
  const parts: [string, number][] = [
    ['○ 안 보임', ls.filter((l) => l.status === 'missing' && !l.evidenceOnly).length],
    ['△ 근거 약함', ls.filter((l) => l.evidenceOnly).length],
    ['? 확인 못함', ls.filter((l) => l.status === 'unknown').length],
    ['✓ 근거 있음', ls.filter((l) => l.status === 'met' && !l.evidenceOnly).length],
  ]
  return parts
    .filter(([, n]) => n)
    .map(([t, n]) => `${t} ${n}`)
    .join(' · ')
}

/** 화면 뼈대 — '자격요건 N줄' · '우대 N줄' 두 칸. */
function LineSections({ view, ctx, note }: { view: Pick<GapView, 'lines' | 'gaps'>; ctx: Ctx; note?: (l: GapLine) => string }) {
  const s = lineSections(view)
  const wide = typeof window === 'undefined' || window.matchMedia('(min-width: 640px)').matches   // 폰에서는 다 접고 '이번 주 먼저 할 것'으로 연다
  const first = wide ? [...s.required, ...s.preferred].find((l) => l.guide && openByDefault(l))?.hash : undefined
  const shows = (l?: GapLine) => !!l && l.status === 'met' && !l.evidenceOnly && !!l.quote
  // '↑ 위와 같은' 은 바로 위 줄이 같은 인용을 펼쳐 보여 줄 때만 — 두 줄 위나 인용이 안 보이는 줄을 가리키지 않게
  const repeat = new Set(
    (['required', 'preferred'] as const).flatMap((k) =>
      s[k].filter((l, i) => shows(l) && shows(s[k][i - 1]) && s[k][i - 1].quote!.text === l.quote!.text).map((l) => l.hash),
    ),
  )
  return (
    <>
      {(['required', 'preferred'] as const).map((k) =>
        s[k].length ? (
          <section key={k} aria-labelledby={`gap-sec-${k}`} className="mt-7 first:mt-0">
            <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-0.5">
              <h2 id={`gap-sec-${k}`} className={h2}>
                {`${SECTION_HEAD[k]} ${s[k].length}줄`}
              </h2>
              <span className={`${cap} tabular-nums`}>{sectionCountText(s[k])}</span>
            </div>
            <ul className={`${card} mt-3 px-3 sm:px-4`}>
              {s[k].map((l) => (
                <GuideRow key={l.hash} l={l} ctx={ctx} note={note ? note(l) : ''} open={l.hash === first} repeat={repeat.has(l.hash)} />
              ))}
            </ul>
          </section>
        ) : null,
      )}
    </>
  )
}

/** 이번 주 먼저 할 것 — 줄로 가는 짧은 요약(내용은 줄에 있다). */
function WeekSummary({ week }: { week: WeekItem[] }) {
  if (!week.length) return null
  return (
    <section aria-labelledby="gap-week" className={`${card} mb-7 px-4 py-3.5 sm:px-[18px]`}>
      <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-0.5">
        <h2 id="gap-week" className={h3}>
          {`${WEEK_HEAD} ${week.length}`}
        </h2>
        <span className={cap}>{WEEK_SUB}</span>
      </div>
      <ol className="mt-1.5">
        {week.map((w, i) => (
          <li key={w.hash}>
            <a href={`#gap-line-${w.hash}`} onClick={() => goLine(w.hash)} className="grid min-h-11 grid-cols-[24px_minmax(0,1fr)] items-start gap-x-2.5 rounded-lg px-1 py-1.5 hover:bg-(--color-hover-bg)">
              <span aria-hidden="true" className={`mt-0.5 grid h-6 w-6 place-items-center rounded-full text-xs font-bold ${i === 0 ? 'bg-(--color-navy) text-white' : 'border-[1.5px] border-(--color-navy) text-(--color-navy)'}`}>
                {i + 1}
              </span>
              <span className="min-w-0 break-keep text-sm text-(--color-text)">
                <span className={`${chipNavy} mr-1.5`}>{WEEK_LABEL[w.kind]}</span>
                <span className="font-medium underline-offset-2 hover:underline">{w.title}</span>
                <span className={`block ${cap} max-sm:line-clamp-1`}>
                  {SECTION_HEAD[w.line.kind]} · {w.line.text}
                </span>
              </span>
            </a>
          </li>
        ))}
      </ol>
    </section>
  )
}

// ── 공고 화면(불러오기와 분리 — 테스트가 그대로 그린다) ──────────────────────

export function GapJobView({
  view,
  marks,
  busy = false,
  onMark = async () => true,
  onInsert = noop,
  onLink = noop,
  onGrade = noop,
  others = [],
  onOther,
  onApply,
}: {
  view: GapView
  marks: GapMark[]
  busy?: boolean
  /** 옛 '줄 하나 펼치기' 자리 — 줄 길잡이는 줄마다 스스로 펼친다(받기만 하고 쓰지 않는다). */
  selected?: string | null
  onSelect?: (id: string) => void
  onMark?: MarkFn
  onInsert?: InsertFn
  onLink?: (ref: string) => void
  onGrade?: GradeFn
  /** 표시가 있는 다른 목표(GET /gap/targets, 지금 목표 빼고). */
  others?: GapTargetRow[]
  onOther?: (t: GapTarget) => void
  /** '이 공고에 지원했어요' — 없으면 단추를 보이지 않는다(기록이 있으면 기록만). */
  onApply?: () => Promise<GapApplication | null>
}) {
  const p = view.posting
  if (view.status === 'gone')
    return (
      <p className="break-keep text-sm text-(--color-text)">
        이 공고는 내려갔어요{p?.title ? `(${p.title})` : ''}. 달아 둔 표시 {marks.length}개는 그대로 남아 있어요.
      </p>
    )
  const week = weekPlan(view, marks)
  const hero = heroGuideText(view, week)
  const ideasReady = view.ideas.status === 'done' || view.ideas.status === 'off' || view.ideas.status === 'failed'
  const ctx: Ctx = {
    lines: view.lines,
    marks,
    busy,
    ideasLabel: view.ideas.label,
    ideasWaiting: view.ideas.status === 'queued' || view.ideas.status === 'running',
    role: false,
    onMark,
    onInsert,
    onLink,
    onGrade,
    builds: [...(ideasReady ? view.ideas.items : []).map((idea) => ({ kind: 'idea' as const, idea })), ...view.projects.map((project) => ({ kind: 'project' as const, project }))],
  }
  return (
    <div className="space-y-0">
      {view.verdict && (
        <div className="mb-5">
          <VerdictCard verdict={view.verdict} />
          <AppliedBar key={view.posting?.key} initial={view.application} onApply={onApply} />
        </div>
      )}
      {view.peers && <div className="mb-5"><PeerCard peers={view.peers} /></div>}
      {!view.verdict && (
      <section aria-label="한눈에" className="grid gap-x-10 gap-y-5 rounded-[14px] bg-(--color-band) px-4 py-[18px] sm:px-6 sm:py-[22px] lg:grid-cols-[minmax(0,1fr)_320px] lg:items-center">
        <div>
          <p className="break-keep text-lg font-bold leading-normal text-(--color-text) sm:text-xl">
            {hero.lead}
            <em className="not-italic text-(--color-navy)">{hero.strong}</em>
            <br />
            {hero.rest}
          </p>
          <p className={`${cap} mt-1.5`}>
            {view.version ? `이력서 v${view.version.seq} · ` : ''}
            {view.compared || '이력서 글과 공고 글을 줄마다 견줬어요. 합격을 뜻하지 않아요.'}
          </p>
        </div>
        <Strip lines={view.lines} />
      </section>
      )}

      <div className="mt-5 grid items-start gap-6 lg:mt-8 lg:grid-cols-[minmax(0,1fr)_340px] lg:gap-10">
        <div className="min-w-0">
          <WeekSummary week={week} />
          <LineSections view={view} ctx={ctx} />
          <InterviewPrep items={view.interview} marks={marks} busy={busy} onMark={onMark} />
          {view.chipOnly.length > 0 && <p className={`${cap} mt-3`}>공고 기술 목록에만 있어요: {view.chipOnly.join(', ')}</p>}
        </div>

        <aside aria-label="조건과 비교 기준" className={`grid gap-4 lg:sticky lg:top-4 ${view.verdict?.reasons.some((r) => view.conditions.some((c) => c.hash === r.hash)) ? 'order-first lg:order-none' : ''}`}>
          {view.conditions.length > 0 && (
            <section aria-labelledby="gap-cond" className={`${card} px-[18px] py-4`}>
              <h3 id="gap-cond" className={h3}>
                지원 조건
              </h3>
              <p className={`${cap} mt-0.5`}>{COND_NOTE}</p>
              <ul className="mt-2.5 space-y-2">
                {view.conditions.map((c) => (
                  <li key={`${c.hash}-${c.kind}`} id={`gap-cond-${c.hash}`} className="flex scroll-mt-4 gap-2 text-[15px] leading-normal text-(--color-text)">
                    <Glyph l={{ status: c.status, evidenceOnly: !!c.unverified }} />
                    <span className="break-keep">
                      <span className="sr-only">{statusLabel(c.status)}: </span>
                      {c.text}
                      {c.detail && <span className={`block ${cap}`}>{c.detail}</span>}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          )}
          {p && view.version && (
            <>
              <div className="max-sm:hidden"><HiringSteps key={p.key} view={view} card /></div>
              <details className={`${card} px-[18px] py-3 sm:hidden`}>
                <summary className={`${h3} min-h-11 cursor-pointer content-center`}>전형 순서와 준비</summary>
                <HiringSteps key={`${p.key}-m`} view={view} />
              </details>
            </>
          )}
          <MyMarks marks={marks} others={others} onOther={onOther} />
        </aside>
      </div>
    </div>
  )
}

// ── 직무 화면 — 같은 A 언어: 한 문장 + 3가지 + 짧은 한눈에(앞 12개, 나머지는 접기) ─────────────

function SkillRow({ s, n, max, open, onToggle }: { s: RoleSkill; n: number; max: number; open?: boolean; onToggle?: (h: string) => void }) {
  const body = (
    <>
      <Glyph l={{ status: s.mine ? 'met' : 'missing', evidenceOnly: false }} />
      <span className="min-w-0">
        <span className="flex items-baseline justify-between gap-2">
          <span className="truncate text-[15px] font-medium text-(--color-text)">
            <span className="sr-only">{s.mine ? '이력서에 보여요' : '이력서에 안 보여요'}: </span>
            {s.name}
          </span>
          <span className="whitespace-nowrap text-[13px] tabular-nums text-(--color-muted)">{roleShortText(s, n)}</span>
        </span>
        {/* 시장에서 찾는 정도(모집 중 공고 수) — 회원의 점수가 아니다. 길이는 scale 로만. */}
        <span aria-hidden="true" className="mt-1 block h-1 overflow-hidden rounded bg-(--color-border-soft)">
          <span className="block h-full origin-left rounded bg-[#8f8bb8]" style={{ transform: `scaleX(${max ? Math.min(1, s.n / max) : 0})` }} />
        </span>
      </span>
    </>
  )
  const cls = 'grid w-full grid-cols-[22px_minmax(0,1fr)] items-center gap-x-2.5 px-2 py-2 text-left'
  if (s.mine || !s.hash || !onToggle) return <div className={cls}>{body}</div>
  return (
    <button type="button" aria-expanded={!!open} aria-controls={`gap-skill-${s.hash}`} onClick={() => onToggle(s.hash)} className={`${cls} min-h-11 rounded-lg ${open ? 'bg-(--color-band)' : 'hover:bg-(--color-hover-bg)'}`}>
      {body}
    </button>
  )
}

function SkillPanel({ s, v, plan, ctx }: { s: RoleSkill; v: RoleView; plan: Plan; ctx: Ctx }) {
  const line = skillLine(s)
  const nx = nextOf(line, null, ctx.marks, s.project ? [{ kind: 'project', project: s.project }] : [])
  return (
    <div id={`gap-skill-${s.hash}`} className="my-2 space-y-2 rounded-lg border border-(--color-border-soft) px-3 py-3">
      <p className="text-[13px] tabular-nums text-(--color-text)">{roleCountText(s, v.n)}</p>
      {roleReqText(s, v.nLines) && <p className={cap}>{roleReqText(s, v.nLines)}</p>}
      {roleChipText(s, v.nChips) && <p className={cap}>{roleChipText(s, v.nChips)}</p>}
      <LineNext line={line} plan={plan} next={nx} ctx={ctx} />
    </div>
  )
}

export function GapRoleView({
  view,
  marks = [],
  busy = false,
  selected = null,
  onSelect = noop,
  onMark = async () => true,
  onInsert = noop,
  onLink = noop,
}: {
  view: RoleView
  marks?: GapMark[]
  busy?: boolean
  selected?: string | null
  onSelect?: (hash: string) => void
  onMark?: MarkFn
  onInsert?: InsertFn
  onLink?: (ref: string) => void
}) {
  const plan = planOfRole(view, marks)
  const ov = roleOverview(view.skills)
  const lines = view.skills.filter((s) => !s.mine && s.hash).map(skillLine)
  const ctx: Ctx = { lines, marks, busy, ideasLabel: '', ideasWaiting: false, role: true, onMark, onInsert, onLink, onGrade: noop }
  const max = Math.max(0, ...view.skills.map((s) => s.n))
  const panel = (list: RoleSkill[]) => {
    const s = list.find((x) => x.hash && x.hash === selected && !x.mine)
    return s ? <SkillPanel s={s} v={view} plan={plan} ctx={ctx} /> : null
  }
  const rows = (list: RoleSkill[]) => (
    <ul className="space-y-0.5">
      {list.map((s) => (
        <li key={s.key}>
          <SkillRow s={s} n={view.n} max={max} open={s.hash === selected} onToggle={onSelect} />
          {s.hash === selected && !s.mine && panel([s])}
        </li>
      ))}
    </ul>
  )
  const notes = (
    <p className={cap}>
      같은 공고가 여러 사이트에 올라오면 한 건으로 셌어요.
      {view.nUnknownCareer > 0 && ` 경력 구간을 모르는 공고 ${view.nUnknownCareer.toLocaleString()}건은 뺐어요.`}
      {view.nUnreadable > 0 && ` 글을 읽지 못한 공고 ${view.nUnreadable.toLocaleString()}건은 뺐어요.`}
    </p>
  )
  if (view.status === 'hidden')
    return (
      <div className="space-y-2">
        <p className="break-keep text-sm text-(--color-text)">공고가 적어 견주지 않아요(모집 중 {view.n}건).</p>
        {notes}
      </div>
    )
  return (
    <div>
      <section aria-label="한눈에" className="rounded-[14px] bg-(--color-band) px-4 py-[18px] sm:px-6 sm:py-[22px]">
        <h3 id="gap-role-title" className="break-keep text-lg font-bold leading-normal text-(--color-text) sm:text-xl">
          {roleSummary(view)}
        </h3>
        <p className={`${cap} mt-1.5`}>
          {ROLE_COMPARED}
          {view.asOf && ` ${asOfText(view.asOf)}`}
        </p>
        {view.status === 'few' && <p className="mt-1 break-keep text-sm text-(--color-text)">공고가 30건보다 적어 비율은 빼고 건수만 보여요.</p>}
      </section>

      {plan.steps.length > 0 && (
        <section aria-labelledby="gap-role-plan" className="mt-5 lg:mt-8">
          <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-0.5">
            <h2 id="gap-role-plan" className={h2}>
              {PLAN_HEAD} {plan.steps.length}가지
            </h2>
            <span className={cap}>이력서에 안 보이는 기술 중 많이 찾는 것부터</span>
          </div>
          <ol className="mt-3.5 grid gap-4 lg:grid-cols-2">
            {plan.steps.map((s, i) => (
              <StepCard key={s.type === 'build' ? s.id : s.type === 'learn' ? `${s.line.hash}:${s.item.ref}` : 'write'} step={s} n={i + 1} ctx={ctx} />
            ))}
          </ol>
          <DoneList plan={plan} ctx={ctx} />
        </section>
      )}

      <section aria-labelledby="gap-role-ov" className="mt-8">
        <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-0.5">
          <h2 id="gap-role-ov" className={h2}>
            자주 찾는 기술 {ov.shown.length + ov.open.length}
          </h2>
          <span className={cap}>막대 = 모집 중 공고에서 찾는 정도 · ○ 기술을 누르면 다음 한 걸음이 열려요</span>
        </div>
        <div className="mt-3 grid gap-4 md:grid-cols-2">
          <div className={`${card} px-2 py-2`}>
            <h3 className={`${h3} px-2 py-1`}>안 보여요 {ov.open.length}</h3>
            {ov.open.length ? rows(ov.open) : <p className={`${cap} px-2 pb-2`}>많이 찾는 기술은 모두 이력서에 보여요.</p>}
          </div>
          <div className={`${card} px-2 py-2`}>
            <h3 className={`${h3} px-2 py-1`}>이력서에 보여요 {ov.shown.length}</h3>
            {rows(ov.shown)}
          </div>
        </div>
        {ov.rest.length > 0 && (
          <details className={`group ${card} mt-4 px-2 py-1`}>
            <summary className={`${summaryCls} ${h3} px-2`}>
              <Caret />
              나머지 {ov.rest.length}개
            </summary>
            <div className="pb-2">{rows(ov.rest)}</div>
          </details>
        )}
        <div className="mt-4">{notes}</div>
      </section>
    </div>
  )
}

// ── 회사 화면 — 같은 A 언어: 한 문장 + 줄 기호 띠 + 3가지 + 두 칸 한눈에('공고 N건 중 k건') + 그 회사 공고 + 접은 나머지 ──────

function CompanySkillRow({ s, n, open, onToggle }: { s: CompanySkill; n: number; open?: boolean; onToggle?: (h: string) => void }) {
  const body = (
    <>
      <Glyph l={{ status: s.mine ? 'met' : 'missing', evidenceOnly: false }} />
      <span className="flex min-w-0 items-baseline justify-between gap-2">
        <span className="truncate text-[15px] font-medium text-(--color-text)">
          <span className="sr-only">{s.mine ? '이력서에 보여요' : '이력서에 안 보여요'}: </span>
          {s.name}
        </span>
        <span className="whitespace-nowrap text-[13px] tabular-nums text-(--color-muted)">{companyCountText(s.k, n)}</span>
      </span>
    </>
  )
  const cls = 'grid w-full grid-cols-[22px_minmax(0,1fr)] items-center gap-x-2.5 px-2 py-2 text-left'
  if (s.mine || !s.hash || !onToggle) return <div className={cls}>{body}</div>
  return (
    <button type="button" aria-expanded={!!open} aria-controls={`gap-coskill-${s.hash}`} onClick={() => onToggle(s.hash)} className={`${cls} min-h-11 rounded-lg ${open ? 'bg-(--color-band)' : 'hover:bg-(--color-hover-bg)'}`}>
      {body}
    </button>
  )
}

function RoleChips({ roles, role, onRole }: { roles: { role: string; n: number }[]; role: string | null; onRole: (r: string) => void }) {
  if (!roles.length) return null
  const one = (r: string, label: string, n: number | null) => (
    <button
      key={r || 'all'}
      type="button"
      aria-pressed={(role ?? '') === r}
      onClick={() => (role ?? '') !== r && onRole(r)}
      className={`inline-flex h-11 items-center whitespace-nowrap rounded-[18px] border px-3 text-[13px] sm:h-8 ${(role ?? '') === r ? 'border-(--color-navy) bg-[#f0eff8] font-bold text-(--color-navy)' : 'border-[#d8d8d8] bg-white text-(--color-text) hover:border-(--color-hover-line)'}`}
    >
      {label}
      {n != null && <span className="ml-1 tabular-nums text-(--color-muted)">{n}</span>}
    </button>
  )
  return (
    <div role="group" aria-label="이 회사의 모집 중 직군" className="flex flex-wrap gap-2">
      {one('', ALL_ROLE_LABEL, null)}
      {roles.map((r) => one(r.role, r.role, r.n))}
    </div>
  )
}

function CompanyPostings({ v, onPosting }: { v: CompanyView; onPosting: (key: string) => void }) {
  if (!v.postings.length) return null
  return (
    <section aria-labelledby="gap-co-posts" className={`${card} px-[18px] py-4`}>
      <h3 id="gap-co-posts" className={h3}>
        이 회사 공고 {v.postings.length}
      </h3>
      <p className={`${cap} mt-0.5`}>공고를 선택하면 필수·우대 요건별 근거 비율과 전형별 준비 과제를 볼 수 있어요.</p>
      <ul className="mt-2 space-y-0.5">
        {v.postings.map((p) => (
          <li key={p.key}>
            <button type="button" onClick={() => onPosting(p.key)} className="min-h-11 w-full break-keep text-left text-sm text-(--color-text) underline underline-offset-2 hover:text-(--color-navy) sm:min-h-0 sm:py-1">
              {p.title}
              {(p.deadline || !p.open) && <span className="text-(--color-muted) no-underline"> · {p.open ? `마감 ${p.deadline!.slice(5, 10)}` : '마감'}</span>}
            </button>
          </li>
        ))}
      </ul>
      {v.nTotal > v.n && <p className={`${cap} mt-1.5`}>모집 중 {v.nTotal.toLocaleString()}건 중 마감이 가까운 {v.n.toLocaleString()}건을 견줬어요.</p>}
    </section>
  )
}

export function GapCompanyView({
  view,
  marks,
  busy = false,
  selected = null,
  onSelect = noop,
  onMark = async () => true,
  onInsert = noop,
  onLink = noop,
  onRole = noop,
  onPosting = noop,
  others = [],
  onOther,
}: {
  view: CompanyView
  marks: GapMark[]
  busy?: boolean
  /** 펼친 기술(skill:<해시>) — 한 번에 하나. 줄은 줄 길잡이가 스스로 펼친다. */
  selected?: string | null
  onSelect?: (id: string) => void
  onMark?: MarkFn
  onInsert?: InsertFn
  onLink?: (ref: string) => void
  /** '' = 그 회사의 개발 공고 전부. */
  onRole?: (role: string) => void
  onPosting?: (key: string) => void
  others?: GapTargetRow[]
  onOther?: (t: GapTarget) => void
}) {
  const chips = <RoleChips roles={view.roles} role={view.role} onRole={onRole} />
  const where = `${view.company.name}${view.role ? ` · ${view.role}` : ''}`
  if (view.status === 'no_postings')
    return (
      <div className="space-y-3">
        {chips}
        <p className="break-keep text-sm text-(--color-text)">지금 {where} 모집 중 공고가 없어요{view.roles.length ? '. 다른 직군을 골라 보세요.' : '.'}</p>
      </div>
    )
  const n = view.n
  const week = weekPlan(view, marks)
  const hero = heroGuideText(view, week)
  const plan = planOf(view, marks)
  const sum = companySummary(view)
  const ctx: Ctx = { lines: view.lines, marks, busy, ideasLabel: view.ideas.label, ideasWaiting: false, role: false, onMark, onInsert, onLink, onGrade: noop, builds: view.projects.map((project) => ({ kind: 'project' as const, project })) }
  const skillLines = view.skills.filter((s) => !s.mine && s.hash).map(companySkillLine)
  const skillCtx: Ctx = { ...ctx, lines: skillLines, role: true }
  const byHash = new Map(view.lines.map((l) => [l.hash, l]))
  const note = (l: GapLine) => companyLineText(byHash.get(l.hash) ?? { k: 0, kReq: 0 }, n)
  const ov = companyOverview(view)
  const skillRows = (list: CompanySkill[]) => (
    <ul className="space-y-0.5">
      {list.map((s) => {
        const id = `skill:${s.hash}`
        const open = !s.mine && !!s.hash && selected === id
        return (
          <li key={s.key}>
            <CompanySkillRow s={s} n={n} open={open} onToggle={() => onSelect(id)} />
            {open && (
              <div id={`gap-coskill-${s.hash}`} className="my-2 space-y-2 rounded-lg border border-(--color-border-soft) px-3 py-3">
                <p className="text-[13px] tabular-nums text-(--color-text)">
                  {companyCountText(s.k, n)}
                  {s.kReq > 0 && ` · 자격요건 줄에 적은 공고 ${s.kReq.toLocaleString()}건`}
                </p>
                <LineNext line={companySkillLine(s)} plan={plan} next={nextOf(companySkillLine(s), null, marks, s.project ? [{ kind: 'project', project: s.project }] : [])} ctx={skillCtx} />
              </div>
            )}
          </li>
        )
      })}
    </ul>
  )
  const noVersion = view.status === 'no_version'
  return (
    <div className="space-y-0">
      <div className="mb-4">{chips}</div>
      {/* 회사 보기는 여러 공고의 줄을 합쳐 점이 수십 개 — 띠 칸을 22rem 으로 묶고 줄바꿈시킨다(auto 면 문장이 한 글자 폭으로 눌린다). */}
      <section aria-label="한눈에" className="grid gap-x-8 gap-y-4 rounded-[14px] bg-(--color-band) px-4 py-[18px] sm:px-6 sm:py-[22px] lg:grid-cols-[minmax(0,1fr)_minmax(0,22rem)] lg:items-center">
        <div className="min-w-0">
          <p className="break-keep text-lg font-bold leading-normal text-(--color-text) sm:text-xl">
            {sum.lead}
            <em className="not-italic text-(--color-navy)">{sum.strong}</em>
            {!noVersion && view.lines.length > 0 && (
              <>
                <br />
                {hero.rest}
              </>
            )}
          </p>
          <p className={`${cap} mt-1.5`}>
            {view.version ? `이력서 v${view.version.seq} · ` : ''}
            {COMPANY_COMPARED}
            {view.asOf && ` ${asOfText(view.asOf)}`}
          </p>
          {noVersion && <p className="mt-1 break-keep text-sm text-(--color-text)">이력서 글을 먼저 적어 주세요. 글이 있어야 공고 줄과 견줄 수 있어요.</p>}
          {view.status === 'no_lines' && <p className="mt-1 break-keep text-sm text-(--color-text)">공고 글이 이미지이거나 자격요건 줄이 따로 없어 줄을 읽지 못했어요.</p>}
        </div>
        {view.lines.length > 0 && <Strip lines={view.lines} />}
      </section>

      <div className="mt-4"><CompanyPostings v={view} onPosting={onPosting} /></div>
      <div className="mt-5 grid items-start gap-6 lg:mt-8 lg:grid-cols-[minmax(0,1fr)_340px] lg:gap-10">
        <div className="min-w-0">
          <WeekSummary week={week} />
          {view.lines.length > 0 && <LineSections view={view} ctx={ctx} note={note} />}

          <section aria-labelledby="gap-co-ov" className="mt-8">
            <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-0.5">
              <h2 id="gap-co-ov" className={h2}>
                자주 요구하는 것 {ov.shown.length + ov.open.length}
              </h2>
              <span className={cap}>이 회사 모집 중 공고에 적힌 기술 · ○ 기술을 누르면 다음 한 걸음이 열려요</span>
            </div>
            <div className="mt-3 grid gap-4 md:grid-cols-2">
              <div className={`${card} px-2 py-2`}>
                <h3 className={`${h3} px-2 py-1`}>안 보여요 {ov.open.length}</h3>
                {ov.open.length ? skillRows(ov.open) : <p className={`${cap} px-2 pb-2`}>자주 요구하는 기술은 모두 이력서에 보여요.</p>}
              </div>
              <div className={`${card} px-2 py-2`}>
                <h3 className={`${h3} px-2 py-1`}>이력서에 보여요 {ov.shown.length}</h3>
                {skillRows(ov.shown)}
              </div>
            </div>
            {ov.rest.length > 0 && (
              <details className={`group ${card} mt-4 px-2 py-1`}>
                <summary className={`${summaryCls} ${h3} px-2`}>
                  <Caret />
                  공고 한 건만 적은 기술 {ov.rest.length}개
                </summary>
                <div className="pb-2">{skillRows(ov.rest)}</div>
              </details>
            )}
          </section>
        </div>

        <aside aria-label="공고와 조건" className="grid gap-4 lg:sticky lg:top-4">
          {view.conditions.length > 0 && (
            <section aria-labelledby="gap-co-cond" className={`${card} px-[18px] py-4`}>
              <h3 id="gap-co-cond" className={h3}>
                지원 조건
              </h3>
              <p className={`${cap} mt-0.5`}>{COND_NOTE}</p>
              <ul className="mt-2.5 space-y-2">
                {view.conditions.map((c) => (
                  <li key={`${c.hash}-${c.kind}`} className="flex gap-2 text-[15px] leading-normal text-(--color-text)">
                    <Glyph l={{ status: c.status, evidenceOnly: false }} />
                    <span className="break-keep">
                      <span className="sr-only">{statusLabel(c.status)}: </span>
                      {c.text}
                      {c.k > 0 && <span className={`block ${cap} tabular-nums`}>{companyCountText(c.k, n)}</span>}
                      {c.detail && <span className={`block ${cap}`}>{c.detail}</span>}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          )}
          <MyMarks marks={marks} others={others} onOther={onOther} />
        </aside>
      </div>
    </div>
  )
}

// ── 기준 고르기 [이 공고 | 회사 | 직무 전체] ─────────────────────────────────

/** 회사 이름으로 찾기 — 모집 중 개발 공고가 있는 회사만(서버가 거른다). 결과는 그 검색어의 것만 그린다. */
export function CompanySearch({ onPick, onClose }: { onPick: (c: CompanyHit) => void; onClose: () => void }) {
  const [q, setQ] = useState('')
  const [res, setRes] = useState<{ q: string; hits: CompanyHit[] | null; error: boolean } | null>(null)
  const want = q.trim()
  useEffect(() => {
    if (!want) return
    let live = true
    const t = setTimeout(() => {
      gapApi.companies({ q: want }).then(
        (hits) => live && setRes({ q: want, hits, error: false }),
        () => live && setRes({ q: want, hits: null, error: true }),
      )
    }, 250)
    return () => {
      live = false
      clearTimeout(t)
    }
  }, [want])
  const cur = res && res.q === want ? res : null
  return (
    <div className="basis-full rounded-xl border border-(--color-border) bg-white px-3 py-3">
      <div className="flex items-center gap-2">
        <label className="min-w-0 flex-1">
          <span className="sr-only">회사 이름</span>
          <input
            type="search"
            value={q}
            maxLength={40}
            autoFocus
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => e.key === 'Escape' && onClose()}
            placeholder="회사 이름으로 찾기"
            className={`${field} mt-0 h-11 sm:h-9`}
          />
        </label>
        <button type="button" onClick={onClose} className={quiet}>
          닫기
        </button>
      </div>
      {want && (
        <div aria-live="polite" className="mt-2">
          {!cur ? (
            <p className={cap}>찾는 중…</p>
          ) : cur.error ? (
            <p className={alertText}>찾지 못했어요. 잠시 뒤 다시 적어 주세요.</p>
          ) : !cur.hits?.length ? (
            <p className={cap}>모집 중 개발 공고가 있는 회사 중에 없어요.</p>
          ) : (
            <ul className="space-y-0.5">
              {cur.hits.map((c) => (
                <li key={c.id}>
                  <button type="button" onClick={() => onPick(c)} className="flex min-h-11 w-full items-baseline justify-between gap-2 rounded-lg px-2 text-left hover:bg-(--color-hover-bg) sm:min-h-9">
                    <span className="truncate text-sm font-medium text-(--color-text)">{c.name}</span>
                    <span className="whitespace-nowrap text-[13px] tabular-nums text-(--color-muted)">모집 중 {c.open.toLocaleString()}건</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}

const segBtn = 'h-11 flex-1 whitespace-nowrap px-3.5 text-sm sm:h-9 sm:flex-none'
const segOn = 'bg-[#f0eff8] font-bold text-(--color-navy)'
const segOff = 'bg-white text-(--color-text) disabled:text-(--color-muted)'
export function TargetPicker({ target, lastJob, lastCompany = null, onPick }: { target: GapTarget; lastJob: string | null; lastCompany?: number | null; onPick: (t: GapTarget, how: 'button' | 'select') => void }) {
  const [searching, setSearching] = useState(false)
  const role = target.kind === 'role' ? target : { role: ROLES[0] as string, career: CAREERS[0] as string }
  const onCompany = () => {
    if (target.kind === 'company') setSearching((x) => !x)
    else if (lastCompany) onPick({ kind: 'company', companyId: lastCompany, role: '' }, 'button')
    else setSearching(true)
  }
  return (
    <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2 sm:flex-none">
      <div role="group" aria-label="기준" className="flex min-w-[240px] flex-1 overflow-hidden rounded-[18px] border border-[#d8d8d8] sm:flex-none">
        <button type="button" aria-pressed={target.kind === 'job'} disabled={target.kind !== 'job' && !lastJob} className={`${segBtn} ${target.kind === 'job' ? segOn : segOff}`} onClick={() => lastJob && onPick({ kind: 'job', key: lastJob }, 'button')}>
          이 공고
        </button>
        <button type="button" aria-pressed={target.kind === 'company'} aria-expanded={searching} className={`${segBtn} border-x border-[#d8d8d8] ${target.kind === 'company' ? segOn : segOff}`} onClick={onCompany}>
          회사
        </button>
        <button type="button" aria-pressed={target.kind === 'role'} className={`${segBtn} ${target.kind === 'role' ? segOn : segOff}`} onClick={() => target.kind !== 'role' && onPick({ kind: 'role', role: role.role, career: role.career }, 'button')}>
          직무 전체
        </button>
      </div>
      {target.kind === 'company' && !searching && (
        <button type="button" className={quiet} onClick={() => setSearching(true)}>
          다른 회사 찾기
        </button>
      )}
      {target.kind === 'role' && (
        <>
          <label className="flex items-center gap-1">
            <span className="sr-only">직군</span>
            <select value={target.role} onChange={(e) => onPick({ ...target, role: e.target.value }, 'select')} className={`${field} mt-0 h-11 w-auto sm:h-9`}>
              {ROLES.map((r) => (
                <option key={r}>{r}</option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-1">
            <span className="sr-only">경력</span>
            <select value={target.career} onChange={(e) => onPick({ ...target, career: e.target.value }, 'select')} className={`${field} mt-0 h-11 w-auto sm:h-9`}>
              {CAREERS.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
        </>
      )}
      {searching && (
        <CompanySearch
          onClose={() => setSearching(false)}
          onPick={(c) => {
            setSearching(false)
            onPick({ kind: 'company', companyId: c.id, role: '' }, 'button')
          }}
        />
      )}
    </div>
  )
}

// ── 불러오기·표시 저장 ─────────────────────────────────────────────

type Loaded = { key: string; job: GapView | null; role: RoleView | null; company?: CompanyView | null; error: string; off: boolean }

const IDEA_POLL_MS = 20000
const IDEA_POLLS = 6

/**
 * 작업 화면 안의 빈칸 화면(`&gap=job:<키>` · `&gap=role:<직군>|<경력>`). 가장 새 버전이 바뀌면 다시 견준다 —
 * 끝냄 표시가 줄을 ✓ 로 바꾸지 않는다. 새 버전의 글이 그 줄을 보여 줄 때만 ✓ 가 된다(서버가 코드로 다시 판정).
 */
export function GapPanel({ rid, versionId, target, onTarget, onBack, onInsert, savedNote = '' }: {
  rid: number
  versionId: number
  target: GapTarget
  /** replace = 고르기 상자·기본값 맞추기(방문 기록을 쌓지 않는다). */
  onTarget: (t: GapTarget, opts?: { replace?: boolean }) => void
  onBack: () => void
  onInsert: (ins: Insert) => void
  /** '새 버전으로 저장했어요.' — 다시 견준 결과가 온 뒤에만 보인다. */
  savedNote?: string
}) {
  const key = `${gapParam(target)}:${versionId}`
  const [tick, setTick] = useState(0)
  const [res, setRes] = useState<Loaded | null>(null)
  const [marks, setMarks] = useState<{ key: string; list: GapMark[] }>({ key: '', list: [] })
  const [grades, setGrades] = useState<{ key: string; map: Record<string, GapIdea['grade']> }>({ key: '', map: {} })
  // 목표마다 펼친 줄 — A 는 처음에 다 접혀 있다(계획 카드가 먼저). null = 접었다.
  const [picked, setPicked] = useState<{ key: string; id: string | null } | null>(null)
  const [targets, setTargets] = useState<GapTargetRow[]>([])
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [lastJob, setLastJob] = useState<string | null>(target.kind === 'job' ? target.key : null)
  const [lastCompany, setLastCompany] = useState<number | null>(target.kind === 'company' ? target.companyId : null)
  const autoDefaults = useRef(false)
  const polls = useRef<{ key: string; n: number }>({ key: '', n: 0 })

  useEffect(() => {
    let live = true
    const done = (r: Omit<Loaded, 'key'>) => live && setRes({ key: `${key}:${tick}`, ...r })
    const fail = (e: unknown) => done({ job: null, role: null, ...loadFailure(e) })
    if (target.kind === 'job') gapApi.view(rid, target.key).then((job) => done({ job, role: null, error: '', off: false }), fail)
    else if (target.kind === 'company') gapApi.company(rid, target.companyId, target.role).then((company) => done({ job: null, role: null, company, error: '', off: false }), fail)
    else gapApi.role(rid, target.role, target.career).then((role) => done({ job: null, role, error: '', off: false }), fail)
    return () => {
      live = false
    }
    // target 은 key 에 다 들어 있다.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, tick, rid])

  // 다른 목표의 표시 개수 — '내 표시' 칸에만 쓴다. 실패해도 화면은 그대로.
  useEffect(() => {
    let live = true
    gapApi.targets().then(
      (t) => live && setTargets(t),
      () => {},
    )
    return () => {
      live = false
    }
  }, [key])

  const cur = isCurrent(res, key, tick) ? res : res && res.key.startsWith(`${key}:`) && !res.error && !res.off ? res : null
  const view = cur?.job ?? null
  const roleView = cur?.role ?? null
  const coView = cur?.company ?? null
  const targetId = view?.targetId ?? roleView?.targetId ?? coView?.targetId ?? null
  const serverMarks = view?.marks ?? roleView?.marks ?? coView?.marks ?? []
  const postingCompany = view?.posting?.companyId ?? null
  const list = marks.key === key ? marks.list : serverMarks
  const ideas: GapIdeas | null = view ? { ...view.ideas, items: view.ideas.items.map((i) => (grades.key === key && i.id in grades.map ? { ...i, grade: grades.map[i.id] } : i)) } : null
  const gradeOf = (l: GapLine): GapLine => (l.guide?.ai && grades.key === key && l.guide.ai.id in grades.map ? { ...l, guide: { ...l.guide, ai: { ...l.guide.ai, grade: grades.map[l.guide.ai.id] } } } : l)
  const viewShown = view ? { ...view, ideas: ideas!, lines: view.lines.map(gradeOf) } : null
  const selected = picked && picked.key === key ? picked.id : null
  const others = targets.filter((t) => t.id !== targetId && t.marks > 0)

  // 직무 기본값 — '직무' 단추로 들어왔으면 서버가 정한 내 경력 구간·직군으로 한 번 맞춘다(기록을 쌓지 않는다).
  useEffect(() => {
    if (!roleView || !autoDefaults.current || target.kind !== 'role') return
    autoDefaults.current = false
    const role = roleView.roleDefault ?? target.role
    const career = roleView.myCareer ?? target.career
    if (role !== target.role || career !== target.career) onTarget({ kind: 'role', role, career }, { replace: true })
  }, [roleView, target, onTarget])

  // AI 초안을 만드는 중이면 조금 뒤 다시 본다(최대 IDEA_POLLS 번).
  const ideasPending = view?.ideas.status === 'queued' || view?.ideas.status === 'running'
  useEffect(() => {
    if (!ideasPending) return
    if (polls.current.key !== key) polls.current = { key, n: 0 }
    if (polls.current.n >= IDEA_POLLS) return
    const t = setTimeout(() => {
      polls.current.n += 1
      setTick((x) => x + 1)
    }, IDEA_POLL_MS)
    return () => clearTimeout(t)
  }, [ideasPending, key, tick])

  const onMark: MarkFn = async (lineHash, lineKind, itemKind, itemRef, status, extra = {}) => {
    if (!targetId) return false
    const reason = status === 'dropped' ? (extra.reason ?? 'other') : null
    const optimistic: GapMark = { lineHash, lineKind, itemKind, itemRef, status, reason, evidenceUrl: extra.evidence_url ?? null, note: extra.note ?? null }
    setBusy(true)
    setErr('')
    const r = await saveMarkFlow(
      list,
      optimistic,
      () => gapApi.mark({ target_id: targetId, line_hash: lineHash, line_kind: lineKind, item_kind: itemKind, item_ref: itemRef, status, reason, evidence_url: extra.evidence_url ?? null, note: extra.note ?? null }),
      (l) => setMarks({ key, list: l }),
    )
    if (!r.ok) setErr(markErrorText(r.error))
    setBusy(false)
    return r.ok
  }
  const onGrade: GradeFn = (ideaId, verdict, reason) => {
    if (!targetId || !ideas) return
    const before = ideas.items.find((i) => i.id === ideaId)?.grade ?? view?.lines.find((l) => l.guide?.ai?.id === ideaId)?.guide?.ai?.grade ?? null
    const next = verdict ? { verdict, reason: verdict === 'bad' ? (reason ?? 'other') : null } : null
    const set = (g: GapIdea['grade']) => setGrades((cur0) => ({ key, map: { ...(cur0.key === key ? cur0.map : {}), [ideaId]: g } }))
    set(next)
    setErr('')
    gapApi.gradeIdea({ target_id: targetId, idea_id: ideaId, verdict, reason: next?.reason ?? null }).then(
      (g) => set(g),
      () => {
        set(before)
        setErr('판정을 저장하지 못했어요. 다시 눌러 주세요.')
      },
    )
  }
  const onLink = (ref: string) => {
    if (targetId) void gapApi.event({ target_id: targetId, event: 'link_click', item_kind: 'learn', item_ref: ref }).catch(() => {})
  }
  const insert: InsertFn = (ins, lineHash, ref) => {
    if (targetId) void gapApi.event({ target_id: targetId, event: 'insert_to_resume', line_hash: lineHash, item_kind: ref === 'line' ? 'line' : 'project', item_ref: ref }).catch(() => {})
    onInsert(ins)
  }
  const remember = (t: GapTarget) => {
    if (t.kind === 'job') setLastJob(t.key)
    if (t.kind === 'company') setLastCompany(t.companyId)
  }
  const pick = (t: GapTarget, how: 'button' | 'select') => {
    remember(t)
    autoDefaults.current = t.kind === 'role' && how === 'button'
    onTarget(t, { replace: how === 'select' })
  }
  const goOther = (t: GapTarget) => {
    remember(t)
    onTarget(t)
  }
  const select = (id: string) => setPicked({ key, id: id === selected ? null : id })

  const head = (
    <div>
      <button type="button" onClick={onBack} className={quiet.replace('text-[13px]', 'text-sm')}>
        ← 점검 화면으로
      </button>
      <div className="mt-2 flex flex-wrap items-end justify-between gap-x-4 gap-y-2">
        <div className="min-w-0">
          <h2 className="break-keep text-2xl font-bold leading-snug text-(--color-text)">{target.kind === 'job' ? VIEW_TITLE : target.kind === 'company' ? COMPANY_TITLE : ROLE_TITLE}</h2>
          {coView && (
            <p className="mt-1 break-keep text-[15px] text-(--color-muted)">
              <b className="font-medium text-(--color-text)">
                {coView.company.name} · {coView.role ?? `${ALL_ROLE_LABEL} 직군`}
              </b>
            </p>
          )}
          {view?.posting && (
            <p className="mt-1 break-keep text-[15px] text-(--color-muted)">
              <b className="font-medium text-(--color-text)">
                {view.posting.company} · {view.posting.title}
              </b>
              {!view.posting.open && <span className="ml-1.5 rounded border border-(--color-text) px-1.5 text-xs font-bold text-(--color-text)">마감</span>}
              {view.posting.open && view.posting.deadline && ` · 마감 ${view.posting.deadline.slice(5, 10)}`}
            </p>
          )}
        </div>
        <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
          <TargetPicker target={target} lastJob={lastJob} lastCompany={target.kind === 'company' ? target.companyId : (postingCompany ?? lastCompany)} onPick={pick} />
          {view?.posting?.path && (
            <a
              href={view.posting.path}
              onClick={(e) => {
                if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return
                e.preventDefault()
                navigate(view.posting!.path)
              }}
              className={pillLine}
            >
              공고 보기
            </a>
          )}
        </div>
      </div>
    </div>
  )

  let body: ReactNode
  if (!cur) body = <p className="text-sm text-(--color-muted)">견주는 중…</p>
  else if (cur.off) body = <p className="break-keep text-sm text-(--color-text)">이 화면은 아직 열리지 않았어요.</p>
  else if (cur.error)
    body = (
      <p className={alertText}>
        {cur.error}{' '}
        <button type="button" onClick={() => setTick((t) => t + 1)} className="text-(--color-navy) underline underline-offset-2">
          다시 견주기
        </button>
      </p>
    )
  else if (coView)
    body = (
      <GapCompanyView
        view={coView}
        marks={list}
        busy={busy}
        selected={selected}
        onSelect={select}
        onMark={onMark}
        onInsert={insert}
        onLink={onLink}
        onRole={(r) => target.kind === 'company' && onTarget({ ...target, role: r }, { replace: true })}
        onPosting={(k) => goOther({ kind: 'job', key: k })}
        others={others}
        onOther={goOther}
      />
    )
  else if (roleView) body = <GapRoleView view={roleView} marks={list} busy={busy} selected={selected} onSelect={select} onMark={onMark} onInsert={insert} onLink={onLink} />
  else if (view?.status === 'no_version') body = <p className="break-keep text-sm text-(--color-text)">이력서 글을 먼저 적어 주세요. 글이 있어야 공고 줄과 견줄 수 있어요.</p>
  else if (view?.status === 'no_lines')
    body = <p className="break-keep text-sm text-(--color-text)">공고 글이 이미지이거나 자격요건 줄이 따로 없어 줄을 읽지 못했어요. ‘공고 보기’에서 원문을 확인해 주세요.</p>
  else if (viewShown)
    body = (
      <>
        {viewShown.status === 'cold' && (
          <ul className="mb-4 list-disc space-y-0.5 pl-5 text-sm text-(--color-text)">
            {coldText(viewShown.cold).map((t) => (
              <li key={t} className="break-keep">
                {t}
              </li>
            ))}
          </ul>
        )}
        <GapJobView view={viewShown} marks={list} busy={busy} selected={selected} onSelect={select} onMark={onMark} onInsert={insert} onLink={onLink} onGrade={onGrade} others={others} onOther={goOther}
          onApply={target.kind === 'job' && viewShown.version ? () => gapApi.applied(rid, target.key) : undefined} />
      </>
    )

  return (
    <div className="space-y-5">
      {savedNote && cur && !cur.error && !cur.off && <p className="break-keep border-l-2 border-(--color-navy) pl-3 text-sm text-(--color-text)">{savedNote} 새 글로 다시 견줬어요.</p>}
      {head}
      {err && (
        <p role="alert" className={alertText}>
          {err}
        </p>
      )}
      {body}
    </div>
  )
}
