import { useContext, useEffect, useState, type MouseEvent, type ReactNode } from 'react'
import { CompanyMark } from '../../../../components/ui'
import { onLinkClick } from '../../../../utils/navigation'
import { accountApi, type Band, type GoalReport, type Plan, type PlanJob, type PlanFix, type PlanGain, type PlanPeers, type PlanProject, type PlanTip, type VerdictPage } from '../../../account/api'
import { ddayLabel } from '../../utils'
import { ago, BAND, FoldedContext } from './band'
import { useAccount } from '../../../account/hooks/useAccount'
import { usePlan } from '../../../account/hooks/usePlan'
import { AutoApplySection } from './AutoApply'
import { AUTO_APPLY } from '../../../account/utils/autoApply'
import { GoalSection } from './GoalSection'
import { useGoal } from '../../../account/hooks/useGoal'
import { FindingCard } from './FindingCard'
import { PlanQueue, QueueRow, Step } from './PlanQueue'

const TOP = 5

/**
 * `/plan` — 조용한 플랜(시안 `_meetings/login-home/mockup-v6-calm.html`). 보이는 건 '오늘 할 일' 3개와 '지금 내기 좋은 곳' 5곳뿐,
 * 모든 공고 판정·빈칸별 효과·목표 계산은 뒤에서 돌고(맨 위 작은 상태 줄), 목표·내 기록 분석·이력서 점검·프로젝트·관심 회사 새 공고는
 * 접힌 칸 안에 예전 구역 그대로 든다. 값은 전부 서버(mypage/plan.py·browse·goal, resume_gap/verdicts)가 센다.
 */
export function MyPlan() {
  const { user } = useAccount()
  const { plan, loading, error, reload } = usePlan()
  const { goal } = useGoal()
  const top = useTopJobs(user?.id ?? null, ['high', 'mid'], TOP)
  const bestJob = useTopJobs(user?.id ?? null, ['high'], 1)
  const [openJob, setOpenJob] = useState<string | null>(null)
  const [folds, setFolds] = useState<Record<string, boolean>>({})
  const [all, setAll] = useState(false)
  if (!user) return null
  if (!plan) {
    return (
      <div className="border-b border-(--color-border-soft) bg-(--color-band) py-7">
        <p className="jd-container text-sm text-[#666]" role="status">
          {error ? (
            <>
              플랜을 불러오지 못했어요.{' '}
              <button type="button" onClick={reload} className="font-bold text-(--color-navy) underline underline-offset-2">
                다시 시도
              </button>
            </>
          ) : loading ? (
            `${user.name} 님의 이번 주 플랜을 만드는 중…`
          ) : null}
        </p>
      </div>
    )
  }
  const screened = plan.screen.status === 'ok'
  const toggle = (id: string) => setFolds((f) => ({ ...f, [id]: !f[id] }))
  const reveal = (id: string) => {
    setFolds((f) => ({ ...f, [id]: true }))
    requestAnimationFrame(() => document.getElementById(id)?.scrollIntoView({ block: 'start', behavior: 'smooth' }))
  }
  const prepare = (key: string) => {
    setAll(false)
    setOpenJob(key)
    requestAnimationFrame(() => document.getElementById('plan-apply')?.scrollIntoView({ block: 'start', behavior: 'smooth' }))
  }
  const pos = goal?.size ? goal.position : null
  const sim = goal?.size && goal.sims_status === 'done' ? goal.sims?.options[0] : null
  const pr = plan.progress
  return (
    <div id="plan" className="border-b-[6px] border-(--color-border-soft) pb-12">
      <PlanTop plan={plan} name={user.name} best={bestJob ?? top} goal={goal} onPrepare={prepare} onOpen={reveal} />
      <div className="jd-container">
        <TopJobs page={top} pinned={bestJob?.groups[0]?.items[0] ?? null} openKey={openJob} setOpenKey={setOpenJob} all={all} setAll={setAll} plan={plan} goalSize={goal?.size ?? null} />
        {AUTO_APPLY && <AutoApplySection />}
        <FoldedContext.Provider value={true}>
          <div className="mt-8 space-y-2.5">
            <Fold id="fold-goal" title={goal?.size ? `${goal.size}까지 남은 길` : '목표까지 남은 길'} open={!!folds['fold-goal']} onToggle={() => toggle('fold-goal')}
              summary={pos ? `지금 ${(pos.high + pos.mid).toLocaleString()}곳${sim && sim.delta.mid + sim.delta.high > 0 ? ` · ${sim.title} 하면 +${sim.delta.mid + sim.delta.high}곳` : ''}` : '가고 싶은 규모를 고르면 무엇이 막는지 보여 드려요'}>
              <GoalSection />
            </Fold>
            <Fold id="fold-tips" title="내 기록 분석" open={!!folds['fold-tips']} onToggle={() => toggle('fold-tips')}
              summary={`지원 ${plan.summary.total}건${plan.peers ? ` · 비슷한 사람 ${plan.peers.n}명과 비교` : ''}${plan.no_reply_count ? ` · 연락 없는 지원 ${plan.no_reply_count}건` : ''}`}>
              <Funnel plan={plan} />
              <TipsSection plan={plan} />
            </Fold>
            {(screened || plan.screen.status === 'no_resume') && (
              <Fold id="fold-fix" title="이력서 점검 결과 전체" open={!!folds['fold-fix']} onToggle={() => toggle('fold-fix')}
                summary={screened ? `빈칸 ${plan.fixes_total}개${pr ? ` · 이전 판보다 유력 ${pr.high_before}→${pr.high_after}곳` : ''}` : '이력서를 저장하면 고칠 곳을 찾아 드려요'}>
                <FixSection plan={plan} />
              </Fold>
            )}
            {plan.project && (
              <Fold id="fold-project" title="이번 주 프로젝트" open={!!folds['fold-project']} onToggle={() => toggle('fold-project')} summary={plan.project.title}>
                <ProjectSection p={plan.project} resumeTo={resumeOf(plan)} />
              </Fold>
            )}
            {plan.companies.length > 0 && (
              <Fold id="fold-news" title="관심 회사 새 공고" open={!!folds['fold-news']} onToggle={() => toggle('fold-news')}
                summary={plan.companies.slice(0, 3).map((c) => c.company).join(' · ')}>
                <CompanyNews plan={plan} />
              </Fold>
            )}
          </div>
        </FoldedContext.Provider>
      </div>
    </div>
  )
}

/** 지금 내기 좋은 곳 — 모든 공고 판정에서 유력·보통을 마감 가까운 순으로 5곳(판정 워커가 뒤에서 채운 표를 읽는다). */
function useTopJobs(uid: number | null, bands: Band[], limit: number): VerdictPage | null {
  const [got, setGot] = useState<{ uid: number; page: VerdictPage } | null>(null)
  const key = bands.join(',')
  useEffect(() => {
    if (uid == null) return
    let live = true
    accountApi.verdicts({ scope: 'all', bands: key.split(',') as Band[], sort: 'deadline', group: 'none', limit }).then(
      (page) => live && setGot({ uid, page }),
      () => {},
    )
    return () => {
      live = false
    }
  }, [uid, key, limit])
  return got && got.uid === uid && got.page.groups.length ? got.page : null
}

const resumeOf = (plan: Plan) => (plan.screen.resume_id ? `/me?tab=resume&id=${plan.screen.resume_id}` : '/me?tab=resume')

const PROJECT_KEY = 'jd.plan.project'
type Started = { id: string; at: number }

function readStarted(): Started | null {
  try {
    return JSON.parse(localStorage.getItem(PROJECT_KEY) ?? 'null') as Started | null
  } catch {
    return null
  }
}

const jump = (id: string) => (e: MouseEvent) => {
  e.preventDefault()
  document.getElementById(id)?.scrollIntoView({ block: 'start', behavior: 'smooth' })
}

type TodoItem = { key: string; title: string; sub: ReactNode; label: string; primary: boolean; to?: string; onClick?: () => void }

function bestGain(gains: Record<string, PlanGain> | undefined): [string, PlanGain] | null {
  const scored = Object.entries(gains ?? {}).filter(([, g]) => g.to_high + g.to_mid > 0)
  scored.sort((a, b) => b[1].to_high * 3 + b[1].to_mid - (a[1].to_high * 3 + a[1].to_mid))
  return scored[0] ?? null
}

const gainText = (g: { to_high: number; to_mid: number }) =>
  [g.to_high ? `유력 +${g.to_high}곳` : null, g.to_mid ? `보통 +${g.to_mid}곳` : null].filter(Boolean).join(' · ')

/** 맨 위 — 뒤에서 도는 일의 상태 줄 + '오늘은 이것만' 3개(빈칸 한 줄 → 지금 낼 곳 → 프로젝트, 효과 숫자는 서버가 다시 판정한 값). */
function PlanTop({ plan, name, best: bestPage, goal, onPrepare, onOpen }: {
  plan: Plan; name: string; best: VerdictPage | null; goal: GoalReport | null; onPrepare: (key: string) => void; onOpen: (id: string) => void
}) {
  const bg = plan.background
  const resumeTo = resumeOf(plan)
  const best = bestGain(bg?.gains)
  const fix = plan.fixes[0]
  const job = bestPage?.groups[0]?.items[0]
  const sim = goal?.size && goal.sims_status === 'done' ? goal.sims?.options[0] : null
  const ob = plan.onboarding
  const needOnboarding = !ob.prefs || !ob.resume || ob.stars < 3
  const items: TodoItem[] = []
  if (plan.screen.status === 'no_resume') {
    items.push({ key: 'resume', title: '이력서 올리기', sub: '올리면 모집 중인 공고를 모두 판정해 드려요', label: '올리러 가기', primary: true, to: resumeTo })
  } else if (best) {
    items.push({
      key: 'gain', title: `이력서에 ${best[0]} 경험 한 줄 적기`, label: '적으러 가기', primary: true, to: resumeTo,
      sub: <>공고 {best[1].jobs.toLocaleString()}곳이 같은 빈칸에 걸려요 · <b className="text-[#0f7b4a]">적으면 {gainText(best[1])}</b></>,
    })
  } else if (fix) {
    items.push({ key: 'fix', title: fixTitle(fix), sub: `판정한 공고 ${plan.screen.jobs}곳 중 ${fix.count}곳이 요구`, label: '고치러 가기', primary: true, to: resumeTo })
  }
  if (job) {
    const v = job.verdict
    items.push({
      key: 'apply', title: `${job.company} · ${job.title}`, label: '지원 준비', primary: !items.length, onClick: () => onPrepare(job.key),
      sub: [v ? BAND[v.band].text : null, ddayLabel(job.always_open ? null : job.dday), v && v.gap_count ? `빈칸 ${v.gap_count}줄` : null, '원문을 열고 내면 기록에 담아 드려요']
        .filter(Boolean).join(' · '),
    })
  }
  if (sim && sim.delta.mid + sim.delta.high > 0) {
    items.push({
      key: 'project', title: `${goal?.size} 목표 프로젝트: ${sim.title}`, label: '자세히', primary: false, onClick: () => onOpen('fold-goal'),
      sub: <>{goal?.size} 공고 {goal?.n?.toLocaleString()}곳을 다시 판정해 보니 <b className="text-[#0f7b4a]">하면 {gainText({ to_high: sim.delta.high, to_mid: sim.delta.mid })}</b></>,
    })
  } else if (plan.project) {
    items.push({
      key: 'project', title: `이번 주 프로젝트: ${plan.project.title}`, label: '시작하기', primary: false, onClick: () => onOpen('fold-project'),
      sub: `끝내면 판정한 공고 ${plan.project.jobs_covered}곳의 빈칸이 채워져요`,
    })
  }
  const quiet = [
    bg ? { on: bg.status === 'done', text: `공고 ${bg.jobs.toLocaleString()}곳 판정 ${bg.status === 'done' ? '완료' : '중'}${bg.judged_s != null ? ` · ${ago(bg.judged_s)}` : ''}` } : null,
    bg?.version ? { on: true, text: `이력서 ${bg.version}번째 판 기준` } : null,
    goal?.size ? { on: goal.sims_status === 'done', text: `목표 ${goal.size} 계산 ${goal.sims_status === 'done' ? '완료' : '중'}` } : null,
  ].filter((x): x is { on: boolean; text: string } => !!x)

  return (
    <div className="border-b border-(--color-border-soft) bg-(--color-band) pt-5 pb-6">
      <div className="jd-container">
        {quiet.length > 0 && (
          <p className="flex flex-wrap gap-1.5" role="status">
            {quiet.map((q) => (
              <span key={q.text} className="inline-flex h-6 items-center gap-1.5 rounded-xl border border-(--color-border) bg-white px-2.5 text-xs text-[#666]">
                <i className={`h-[7px] w-[7px] rounded-full ${q.on ? 'bg-[#0f7b4a]' : 'animate-pulse bg-[#bbb]'}`} />
                {q.text}
              </span>
            ))}
          </p>
        )}
        <h1 className="mt-2.5 break-keep text-[19px] sm:text-[22px] font-bold tracking-[-0.22px] text-[#272727]">
          {name} 님, 오늘은 <em className="not-italic text-(--color-accent)">이것만</em> 하면 돼요
        </h1>
        {needOnboarding && (
          <div className="mt-3 flex flex-wrap items-center gap-x-3.5 gap-y-2 rounded-xl border border-dashed border-(--color-navy) bg-white px-[18px] py-3 text-[13px]">
            <b className="text-sm text-[#272727]">세 가지만 채우면 나에게 맞는 공고부터 보여요</b>
            <Todo done={ob.prefs} to="/me?tab=prefs">① 관심 분야 30초</Todo>
            <Todo done={ob.resume} to="/me?tab=resume">② 이력서 올리기</Todo>
            <Todo done={ob.stars >= 3} to="/jobs">③ 공고 3개 찜 ({Math.min(ob.stars, 3)}/3)</Todo>
          </div>
        )}
        {items.length > 0 && (
          <ol className="mt-3.5 overflow-hidden rounded-[14px] border border-(--color-border) bg-white">
            {items.map((t, i) => (
              <li key={t.key} className={`grid grid-cols-[26px_minmax(0,1fr)] items-center gap-x-3 gap-y-2 border-t border-(--color-border-soft) px-4 py-3.5 first:border-t-0 sm:grid-cols-[26px_minmax(0,1fr)_auto] ${i === 0 ? 'bg-[#f6f5fc]' : ''}`}>
                <span className={`grid h-[26px] w-[26px] place-items-center rounded-full text-[13px] font-bold ${i === 0 ? 'bg-(--color-navy) text-white' : 'border-[1.5px] border-(--color-navy) text-(--color-navy)'}`}>{i + 1}</span>
                <span className="min-w-0">
                  <b className="block truncate text-[15px] text-[#272727]">{t.title}</b>
                  <span className="mt-0.5 block text-[12.5px] text-[#666]">{t.sub}</span>
                </span>
                {t.to ? (
                  <a href={t.to} onClick={onLinkClick(t.to)} className={`col-start-2 justify-self-start sm:col-start-auto ${btn(t.primary)}`}>{t.label}</a>
                ) : (
                  <button type="button" onClick={t.onClick} className={`col-start-2 justify-self-start sm:col-start-auto ${btn(t.primary)}`}>{t.label}</button>
                )}
              </li>
            ))}
          </ol>
        )}
      </div>
    </div>
  )
}

const btn = (primary: boolean) =>
  `inline-flex h-8 items-center whitespace-nowrap rounded-2xl px-3.5 text-[13px] font-medium ${primary ? 'bg-(--color-navy) text-white' : 'border border-(--color-navy) bg-white text-(--color-navy)'}`

function TopJobs({ page, pinned, openKey, setOpenKey, all, setAll, plan, goalSize }: {
  page: VerdictPage | null; pinned: PlanJob | null; openKey: string | null; setOpenKey: (k: string | null) => void; all: boolean
  setAll: (v: boolean) => void; plan: Plan; goalSize: GoalReport['size']
}) {
  const list = page?.groups[0]?.items ?? []
  // 오늘 할 일 2번으로 고른 공고(유력 중 마감이 가장 가까운 곳)는 마감 순 5곳 밖일 수 있다 — '지원 준비'가 열 줄이 있게 맨 위에 붙인다
  const rows = pinned && !list.some((j) => j.key === pinned.key) ? [pinned, ...list.slice(0, TOP - 1)] : list
  const n = page ? page.counts.high + page.counts.mid : null
  return (
    <section id="plan-apply" aria-label="지금 내기 좋은 곳" className="scroll-mt-28 pt-8">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1 pl-[10px]">
        <h2 className="text-[18px] sm:text-[20px] font-bold tracking-[-0.2px] text-[#272727]">지금 내기 좋은 곳</h2>
        <button type="button" aria-expanded={all} onClick={() => setAll(!all)} className="ml-auto text-[13px] font-medium text-(--color-navy)">
          {all ? '접기 ▴' : `전체${n != null ? ` ${n.toLocaleString()}곳` : ''} · 정렬·묶기 ›`}
        </button>
      </div>
      <p className="mt-0.5 pl-[10px] text-[13px] text-[#666]">유력·보통 중 마감 가까운 순 — 판정은 이력서를 고칠 때마다 저절로 다시 돼요</p>
      {all ? (
        <FoldedContext.Provider value={true}>
          <PlanQueue queue={plan.queue} screened={plan.screen.status === 'ok'} goalSize={goalSize} />
        </FoldedContext.Provider>
      ) : (
        <div className="mt-3 overflow-hidden rounded-xl border border-(--color-border)">
          {!page && <p className="px-5 py-6 text-center text-sm text-[#666]" role="status">공고를 고르는 중…</p>}
          {page && rows.length === 0 && <p className="px-5 py-6 text-center text-sm text-[#666]">지금 유력·보통인 공고가 없어요. 이력서를 고치면 다시 판정해 드려요.</p>}
          {rows.map((j) => (
            <QueueRow key={j.key} j={j} open={openKey === j.key} onToggle={() => setOpenKey(openKey === j.key ? null : j.key)} />
          ))}
          {n != null && n > rows.length && (
            <button type="button" onClick={() => setAll(true)} className="block w-full border-t border-(--color-border-soft) bg-white p-3 text-center text-[13px] font-bold text-(--color-navy) hover:bg-hover-bg">
              더 보기 ▾
            </button>
          )}
        </div>
      )}
    </section>
  )
}

function Fold({ id, title, summary, open, onToggle, children }: { id: string; title: string; summary: ReactNode; open: boolean; onToggle: () => void; children: ReactNode }) {
  return (
    <div id={id} className="scroll-mt-28 rounded-xl border border-(--color-border) bg-white">
      <button type="button" aria-expanded={open} onClick={onToggle} className="flex w-full flex-wrap items-center gap-x-2.5 gap-y-0.5 px-4 py-3.5 text-left">
        <b className="text-[15px] text-[#272727]">{title}</b>
        <span className="min-w-0 flex-1 truncate text-[13px] text-[#666]">{summary}</span>
        <span className="text-[13px] text-(--color-navy)">{open ? '접기 ▴' : '자세히 ›'}</span>
      </button>
      {open && <div className="border-t border-(--color-border-soft) px-2 pb-5 sm:px-3">{children}</div>}
    </div>
  )
}

/** 지원 퍼널(지금까지 지원 › 서류 합격 › …) — 예전 맨 위 줄을 '내 기록 분석' 안으로 옮겼다. */
function Funnel({ plan }: { plan: Plan }) {
  const f = plan.summary.funnel
  return (
    <div className="mt-4 flex flex-wrap items-center gap-x-[18px] gap-y-1.5 pl-[10px] text-[13px] text-[#666]">
      {f.slice(0, 4).map((x, i) => (
        <span key={x.stage}>
          {i > 0 && <span className="mr-[18px] text-[#c4c4c4]">›</span>}
          {i === 0 ? '지금까지 ' : ''}
          <b className="tabular-nums text-[#272727]">{x.count}</b> {x.label}
          {i === 1 && plan.summary.total > 0 && ` (${Math.round(x.rate * 100)}%)`}
        </span>
      ))}
      <span className="text-[#c4c4c4]">›</span>
      <span>
        최종 <b className="tabular-nums text-[#272727]">{f[4]?.count ?? 0}</b>
      </span>
      {plan.next_event && (
        <a href="/me" onClick={onLinkClick('/me')} className="w-full font-bold text-(--color-navy) sm:ml-auto sm:w-auto">
          다음 일정 · {fmtDay(plan.next_event.on_date)} {plan.next_event.company ?? plan.next_event.title} {plan.next_event.label} ›
        </a>
      )}
    </div>
  )
}

function Todo({ done, to, children }: { done: boolean; to: string; children: ReactNode }) {
  if (done) return <span className="inline-flex h-[30px] items-center px-1 text-[#999] line-through">✓ {children}</span>
  return (
    <a href={to} onClick={onLinkClick(to)} className="inline-flex h-[30px] items-center rounded-[15px] border border-[#cfcbe8] px-3 text-[#272727] hover:border-(--color-navy)">
      {children}
    </a>
  )
}

function fmtDay(iso: string) {
  const d = new Date(iso + 'T00:00:00')
  return `${d.getMonth() + 1}/${d.getDate()}(${'일월화수목금토'[d.getDay()]})`
}

function fixTitle(f: PlanFix) {
  if (f.kind === 'evidence') return `${f.name} — 기술 칸에만 있고 경력·프로젝트에 근거가 없어요`
  if (f.key.startsWith('tx:')) return `'${f.name}' 근거가 이력서에 없어요`
  return `${f.name} 경험이 이력서에 없어요`
}

function Delta({ n, up = false }: { n: number; up?: boolean }) {
  if (n === 0) return null
  const good = up ? n > 0 : n < 0
  return <span className={`text-xs font-bold ${good ? 'text-[#0f7b4a]' : 'text-(--color-accent)'}`}>{n > 0 ? '▲' : '▼'}{Math.abs(n)}</span>
}

function FixSection({ plan }: { plan: Plan }) {
  const rid = plan.screen.resume_id
  const resumeTo = rid ? `/me?tab=resume&id=${rid}` : '/me?tab=resume'
  if (plan.screen.status === 'no_resume') {
    return (
      <section id="plan-fix" className="scroll-mt-28 pt-9">
        <H2 n="①" title="이번 주 이력서, 여기를 고치면 좋아요" />
        <div className="mt-4 rounded-xl border border-(--color-border) p-5 text-sm text-[#444]">
          이력서 본문을 저장하면 지원 큐의 공고들과 줄마다 견줘, 여러 곳에 걸리는 빈칸부터 알려 드려요.{' '}
          <a href={resumeTo} onClick={onLinkClick(resumeTo)} className="font-bold text-(--color-navy) underline underline-offset-2">
            이력서 쓰러 가기
          </a>
        </div>
      </section>
    )
  }
  const jobs = Math.max(1, plan.screen.jobs)
  const pr = plan.progress
  return (
    <section id="plan-fix" className="scroll-mt-28 pt-9">
      <H2 n="①" title="이번 주 이력서, 여기를 고치면 좋아요" ai link={{ to: resumeTo, label: '이력서 열기 ›' }} />
      <p className="mt-0.5 pl-[10px] text-sm sm:text-base leading-6 text-[#666]">
        지원 큐의 앞쪽 공고 {plan.screen.jobs}곳과 가장 새 이력서{plan.screen.version ? `(${plan.screen.version}번째 판)` : ''}를 견줘, 많은 공고에 걸리는 빈칸부터 골랐어요.
      </p>
      <div className="mt-4 grid gap-2.5 lg:grid-cols-[1.1fr_1fr]">
        <div className="min-w-0 rounded-xl border border-(--color-border) bg-white px-[18px] py-3">
          {pr && (
            <div className="border-b border-(--color-border-soft) pb-3">
              <p className="flex flex-wrap gap-x-4 gap-y-1 text-[13px] text-[#666]">
                <span>
                  {pr.prev_version}번째 판 → 지금 판 · 판정 '유력' <b className="text-[15px] text-[#272727]">{pr.high_before} → {pr.high_after}곳</b>{' '}
                  <Delta n={pr.high_after - pr.high_before} up />
                </span>
                <span>
                  빈칸 <b className="text-[15px] text-[#272727]">{pr.gaps_before} → {pr.gaps_after}개</b> <Delta n={pr.gaps_after - pr.gaps_before} />
                </span>
              </p>
              {pr.filled.length > 0 && <p className="mt-1 text-[12.5px] text-[#0f7b4a]">채워진 빈칸: {pr.filled.join('·')}</p>}
              <p className="mt-1 text-xs text-[#999]">같은 공고 {pr.jobs}곳을 이전 판 이력서로 다시 판정해 견줬어요.</p>
            </div>
          )}
          {plan.fixes.length === 0 && <p className="py-4 text-sm text-[#666]">판정한 공고들에 걸리는 빈칸이 없어요. 지원 큐에서 바로 내 보세요.</p>}
          {plan.fixes.map((f) => {
            const fill = Math.max(1, Math.round((f.count / jobs) * 5))
            const toProject = !!f.project && f.project === plan.project?.id
            return (
              <div key={f.key} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 border-t border-(--color-border-soft) py-3 first:border-t-0">
                <span className="text-[15px] font-semibold text-[#272727]">
                  <span aria-hidden className="mr-1.5 inline-flex gap-0.5 align-[-1px]">
                    {[0, 1, 2, 3, 4].map((k) => (
                      <i key={k} className={`h-3 w-1.5 rounded-sm ${k < fill ? 'bg-(--color-accent)' : 'bg-[#e2e2e2]'}`} />
                    ))}
                  </span>
                  {fixTitle(f)}
                </span>
                {toProject ? (
                  <a href="#plan-project" onClick={jump('plan-project')} className="row-span-2 inline-flex h-[30px] items-center whitespace-nowrap rounded-2xl bg-(--color-navy) px-3 text-[13px] font-medium text-white">
                    ② 프로젝트로 채우기
                  </a>
                ) : (
                  <a href={resumeTo} onClick={onLinkClick(resumeTo)} className="row-span-2 inline-flex h-[30px] items-center whitespace-nowrap rounded-2xl border border-(--color-navy) px-3 text-[13px] font-medium text-(--color-navy)">
                    이력서에서 고치기
                  </a>
                )}
                <span className="text-[13px] text-[#666]">
                  판정한 공고 {plan.screen.jobs}곳 중 {f.count}곳이 요구 · {f.jobs.slice(0, 3).map((j) => j.company).join('·')}
                </span>
              </div>
            )
          })}
          {plan.fixes_total > plan.fixes.length && <p className="pt-1 text-xs text-[#999]">외 {plan.fixes_total - plan.fixes.length}개는 공고 화면에서 줄마다 볼 수 있어요</p>}
        </div>
        <FindingCard findings={plan.findings} resumeTo={resumeTo} />
      </div>
    </section>
  )
}

function ProjectSection({ p, resumeTo }: { p: PlanProject; resumeTo: string }) {
  const [started, setStarted] = useState(() => readStarted()?.id === p.id)
  const [writing, setWriting] = useState(false)
  const [copied, setCopied] = useState(false)
  const sentence = `${p.title} — ${p.build.join(', ')}. 결과: ${p.done_when}`
  const copy = () =>
    navigator.clipboard?.writeText(sentence).then(
      () => setCopied(true),
      () => setCopied(false),
    )
  const start = () => {
    try {
      localStorage.setItem(PROJECT_KEY, JSON.stringify({ id: p.id, at: Date.now() } satisfies Started))
    } catch {
      /* 저장 못 하면 이번 화면에서만 */
    }
    setStarted(true)
  }
  const first = p.job_keys[0] ? `/jobs/${p.job_keys[0]}` : null
  const done = p.done_when.split('[측정값]')
  return (
    <section id="plan-project" className="scroll-mt-28 pt-9">
      <H2 n="②" title="이번 주에 이 프로젝트 하나만 해 보세요" ai />
      <p className="mt-0.5 pl-[10px] text-sm sm:text-base leading-6 text-[#666]">빈칸을 가장 많이 덮는 것 하나만 골랐어요. 끝내면 이력서에 바로 적을 수 있게 증거까지 남겨요.</p>
      <div className="mt-4 grid overflow-hidden rounded-xl border border-(--color-border) lg:grid-cols-[1.25fr_1fr]">
        <div className="min-w-0 px-5 py-5 sm:px-[22px]">
          <h3 className="text-lg font-bold tracking-[-0.2px] text-[#272727]">{p.title}</h3>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {p.stacks.map((s) => (
              <span key={s} className="inline-flex h-[22px] items-center rounded-[11px] bg-[#f1f0f8] px-2 text-xs font-medium text-(--color-navy)">#{s}</span>
            ))}
          </div>
          <ol className="mt-3.5 ml-[18px] list-decimal space-y-1 text-sm text-[#272727]">
            {p.build.map((b) => (
              <li key={b}>{b}</li>
            ))}
          </ol>
          <p className="mt-3 rounded-lg border border-dashed border-(--color-border) px-2.5 py-2 text-[13px] text-[#272727]">
            끝났다는 기준:{' '}
            {done.map((t, k) => (
              <span key={k}>
                {t}
                {k < done.length - 1 && <code className="rounded-sm bg-[#fff0a8] px-[3px] font-[inherit]">[측정값]</code>}
              </span>
            ))}
          </p>
        </div>
        <div className="min-w-0 border-t border-(--color-border-soft) bg-(--color-band) px-5 py-5 sm:px-[22px] lg:border-t-0 lg:border-l">
          <p className="mb-1.5 text-[13px] font-bold text-[#272727]">이 프로젝트로 채워지는 빈칸</p>
          <ul>
            {p.covers.map((c) => (
              <li key={c.name} className="flex gap-2 border-t border-(--color-border-soft) py-1.5 text-[13px] first:border-t-0">
                <span className="mt-px grid h-[18px] w-[18px] flex-none place-items-center rounded-full bg-[#0f7b4a] text-[11px] text-white">✓</span>
                <span>
                  {c.name} <span className="text-xs text-[#999]">· {c.companies.join('·')}{c.count > c.companies.length ? ` 외 ${c.count - c.companies.length}곳` : ''}</span>
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-sm font-bold text-[#0f7b4a]">끝내면 판정한 공고 {p.jobs_covered}곳의 빈칸이 채워져요</p>
          <div className="mt-3.5 flex flex-wrap gap-1.5">
            {started ? (
              <span className="inline-flex h-[30px] items-center rounded-2xl bg-[#eaf7f0] px-3 text-[13px] font-medium text-[#0f7b4a]">✓ 이번 주에 하는 중</span>
            ) : (
              <button type="button" onClick={start} className="h-[30px] rounded-2xl bg-(--color-navy) px-3 text-[13px] font-medium text-white">
                이번 주에 하기
              </button>
            )}
            <button type="button" onClick={() => setWriting((v) => !v)} aria-expanded={writing} className="h-[30px] rounded-2xl border border-(--color-navy) px-3 text-[13px] font-medium text-(--color-navy)">
              이미 해 봤어요 — 이력서에 적기
            </button>
            {first && (
              <a href={first} onClick={onLinkClick(first)} className="inline-flex h-[30px] items-center rounded-2xl border border-[#dcdcdc] px-3 text-[13px] text-[#666]">
                단계·배울 것 자세히 보기
              </a>
            )}
          </div>
          {writing && (
            <div className="mt-3 rounded-lg border border-dashed border-(--color-navy) bg-white p-3 text-[13px]">
              <p className="text-xs font-bold text-(--color-navy)">이력서 프로젝트 칸에 넣을 문장 초안</p>
              <p className="mt-1 leading-relaxed text-[#272727]">{sentence}</p>
              <p className="mt-1 text-xs text-[#666]">[측정값] 자리는 실제 숫자만 넣으세요. 이력서에 적고 저장하면 다음 판정부터 이 빈칸이 빠져요.</p>
              <div className="mt-2 flex flex-wrap gap-1.5">
                <button type="button" onClick={() => void copy()} className="h-[30px] rounded-2xl bg-(--color-navy) px-3 text-[13px] font-medium text-white">
                  {copied ? '✓ 복사했어요' : '문장 복사'}
                </button>
                <a href={resumeTo} onClick={onLinkClick(resumeTo)} className="inline-flex h-[30px] items-center rounded-2xl border border-(--color-navy) px-3 text-[13px] font-medium text-(--color-navy)">
                  이력서에 붙여 넣기 ›
                </a>
              </div>
            </div>
          )}
        </div>
      </div>
    </section>
  )
}

function PeerCard({ peers }: { peers: PlanPeers }) {
  const m = peers.mine
  const g = peers.gpa
  const pos = (v: number) => (g ? Math.max(0, Math.min(100, ((v - g.p25) / Math.max(0.01, g.p75 - g.p25)) * 50 + 25)) : 50)
  const top = peers.certs[0]
  const head =
    m.gpa_above != null ? `합격자 중 학점 상위 ${100 - m.gpa_above}%` : m.toeic_above != null ? `합격자 중 토익 상위 ${100 - m.toeic_above}%` : `합격자 ${peers.n}명과 견줬어요`
  return (
    <div className="flex min-w-0 flex-col gap-2 rounded-xl border border-(--color-border) px-[18px] py-4">
      <span className="text-[13px] text-[#666]">나와 비슷한 사람은</span>
      <span className="text-[17px] font-bold tracking-[-0.2px] text-[#272727]">{head}</span>
      {g && m.gpa != null && (
        <div>
          <div className="relative mt-3 h-7 rounded-md bg-[#efedf8]">
            <span className="absolute inset-y-0 left-1/4 w-1/2 rounded-md bg-[#c9c5ea]" />
            <span className="absolute inset-y-0 left-1/2 w-px bg-(--color-navy) opacity-50" />
            <span className="absolute -inset-y-1.5 w-[3px] rounded bg-(--color-accent)" style={{ left: `${pos(m.gpa)}%` }}>
              <span className="absolute -top-4 -left-1 text-[11px] font-bold text-(--color-accent)">나</span>
            </span>
          </div>
          <div className="mt-1 flex justify-between text-[11px] text-[#999]">
            <span>하위 25% {g.p25}</span>
            <span>중간 {g.p50}</span>
            <span>상위 25% {g.p75}</span>
          </div>
        </div>
      )}
      <p className="text-[12.5px] text-[#272727]">
        토익 <b>{m.toeic ?? '없음'}</b>
        {peers.toeic ? ` · 합격자 중간 ${peers.toeic.p50}` : ''}
        {top && (
          <>
            {' '}· 자격증 <b>{top[0]}</b> 합격자 {top[2]}% {m.certs.includes(top[0]) ? '— 나도 있음' : '— 나는 없음'}
          </>
        )}
      </p>
      <span className="text-[11.5px] text-[#999]">서류 합격 후기 {peers.n}건 · {peers.label} · 같은 직무군·채용 형태끼리만 비교</span>
    </div>
  )
}

function TipsSection({ plan }: { plan: Plan }) {
  const K: Record<PlanTip['key'], string> = { resume: '어느 이력서가 붙었나', timing: '언제 냈을 때 붙었나', size: '어느 규모에서 붙었나' }
  const total = plan.summary.total
  const adv = plan.peer_advice
  const tips = plan.tips.filter((t) => t.key === 'resume' || t.enough)
  return (
    <section id="plan-tips" className="scroll-mt-28 pt-9">
      <H2 n="④" title="내 기록으로 본 서류 합격률 올리는 법" link={{ to: '/me', label: '지원 기록 ›' }} />
      <p className="mt-0.5 pl-[10px] text-sm sm:text-base leading-6 text-[#666]">
        내 지원 {total}건의 결과와, 같은 직무군·채용 형태로 서류에 붙은 사람들을 견줬어요. 무리마다 3건이 넘어야 결론을 내요.
      </p>
      <div className="mt-4 grid gap-2.5 md:grid-cols-3">
        {plan.peers && <PeerCard peers={plan.peers} />}
        {adv && (
          <div className="flex min-w-0 flex-col gap-2 rounded-xl border border-(--color-border) px-[18px] py-4">
            <span className="text-[13px] text-[#666]">그래서 할 일</span>
            <span className="text-[17px] font-bold tracking-[-0.2px] text-[#272727]">{adv.title}</span>
            <p className="text-[13px] text-[#666]">{adv.detail}</p>
            {adv.action === 'project' && (
              <a href="#plan-project" onClick={jump('plan-project')} className="mt-auto text-[13px] font-bold text-(--color-navy)">
                ② 프로젝트 보기 ›
              </a>
            )}
          </div>
        )}
        {tips.map((t) => {
          const max = Math.max(1, ...t.bars.map((b) => (b.n ? b.k / b.n : 0)))
          return (
            <div key={t.key} className="flex min-w-0 flex-col gap-2 rounded-xl border border-(--color-border) px-[18px] py-4">
              <span className="text-[13px] text-[#666]">{K[t.key]}</span>
              <span className={`text-[17px] font-bold tracking-[-0.2px] ${t.enough ? 'text-[#272727]' : 'text-[#999]'}`}>{t.title}</span>
              {t.bars.length > 0 && (
                <div className="space-y-1.5 text-[12.5px]">
                  {t.bars.map((b) => (
                    <div key={b.label} className="grid grid-cols-[minmax(0,88px)_1fr_44px] items-center gap-2">
                      <span className="truncate">{b.label}</span>
                      <i className="block h-2 rounded bg-[#e9e7f5]">
                        <i className="block h-full rounded bg-(--color-navy)" style={{ width: `${b.n ? ((b.k / b.n) / max) * 100 : 0}%` }} />
                      </i>
                      <span className="text-right tabular-nums text-[#666]">{b.k}/{b.n}</span>
                    </div>
                  ))}
                </div>
              )}
              {t.enough && t.action && (
                <a href={t.action.href} onClick={onLinkClick(t.action.href)} className="mt-auto text-[13px] font-bold text-(--color-navy)">
                  {t.action.label} ›
                </a>
              )}
              <span className="text-[11.5px] text-[#999]">{t.basis}</span>
            </div>
          )
        })}
      </div>
    </section>
  )
}

function CompanyNews({ plan }: { plan: Plan }) {
  return (
    <section aria-label="관심 회사의 새 공고" className="pt-9">
      <H2 n="C" title="관심 회사에 새 공고가 올라왔어요" />
      <p className="mt-0.5 pl-[10px] text-sm sm:text-base leading-6 text-[#666]">찜하거나 지원한 회사가 이번 주에 새로 낸 공고예요.</p>
      <div className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        {plan.companies.map((c) => {
          const to = `/?company=${encodeURIComponent(c.company_slug)}`
          return (
            <a key={c.company_id} href={to} onClick={onLinkClick(to)} className="flex min-w-0 flex-col gap-2.5 rounded-xl border border-(--color-border) px-4 py-3.5 hover:border-[#272727]">
              <span className="flex items-center gap-2.5">
                <span className="grid h-10 w-10 flex-none place-items-center overflow-hidden rounded-lg border border-(--color-border-soft) bg-white">
                  <CompanyMark name={c.company} logo={c.logo} size={28} />
                </span>
                <span className="min-w-0">
                  <span className="block truncate text-sm font-bold text-[#272727]">{c.company}</span>
                  <span className="block text-xs text-[#999]">{c.source === 'applied' ? '지원한 회사' : '찜한 회사'}</span>
                </span>
                <span className="ml-auto whitespace-nowrap text-[13px] font-bold text-(--color-accent)">새 공고 {c.count}</span>
              </span>
              <span className="space-y-1 text-[13px]">
                {c.jobs.map((j) => (
                  <span key={j.key} className="flex min-w-0 gap-1.5">
                    <span className="h-[17px] flex-none rounded bg-(--color-accent) px-1 text-[11px] font-bold leading-[17px] text-white">N</span>
                    <span className="truncate">{j.title}</span>
                  </span>
                ))}
              </span>
            </a>
          )
        })}
      </div>
    </section>
  )
}

function H2({ n, title, ai, link }: { n: string; title: string; ai?: boolean; link?: { to: string; label: string } }) {
  if (useContext(FoldedContext)) return null
  return (
    <div className="flex flex-wrap items-center justify-between gap-2.5 pl-[10px]">
      <h2 className="text-[19px] sm:text-[22px] font-bold leading-8 tracking-[-0.22px] text-[#272727]">
        <Step n={n} />
        {title}
        {ai && <span className="ml-1.5 inline-flex h-5 items-center rounded-[10px] bg-[#f1f3f5] px-[7px] align-[3px] text-[11px] font-medium text-[#666]">AI 초안 · 검토 전</span>}
      </h2>
      {link && (
        <a href={link.to} onClick={onLinkClick(link.to)} className="text-[13px] text-[#666] hover:text-[#272727]">
          {link.label}
        </a>
      )}
    </div>
  )
}
