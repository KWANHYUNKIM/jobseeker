import { useContext, useState, type ReactNode } from 'react'
import { CompanyMark } from '../../../../components/ui'
import { onLinkClick } from '../../../../utils/navigation'
import type { GoalSize, PlanJob } from '../../../account/api'
import { BAND, FoldedContext } from './band'
import { ApplyButton } from '../../../account/components/ApplyButton'
import { rememberLeave } from '../../../account/utils/pendingApply'
import { ddayLabel, ddayUrgent, SIZE_SHORT } from '../../utils'
import { Asked } from './Asked'
import { accountApi } from '../../../account/api'
import { useAutoApply } from '../../../account/hooks/useAutoApply'
import { AUTO_APPLY } from '../../../account/utils/autoApply'
import { VerdictBrowser } from './VerdictBrowser'

type View = 'star' | 'fit' | 'high'
type Scope = 'all' | 'queue' | 'star'
const SHOW = 8
const SCOPE_KEY = 'jd.plan.scope.v1'
const readScope = (): Scope => {
  const s = localStorage.getItem(SCOPE_KEY)
  return s === 'queue' || s === 'star' ? s : 'all'
}


/**
 * ③ 지금 지원하면 좋은 곳 — 찜했는데 안 낸 곳 · 맞춤 상위 중 안 낸 곳 · 판정 '유력'만. 마감 가까운 순(서버가 정렬).
 * '지원 준비'는 반자동이다: 이 공고와 내 이력서의 빈칸을 보이고, 원문 지원 페이지를 열고(돌아오면 ReturnPrompt 가 묻는다),
 * 마지막 제출은 본인이 누른다 — 사이트 약관(원티드 매크로·봇 금지, ATS 지원 API 는 회사 키 전용) 때문에 대신 제출하지 않는다.
 */
export function PlanQueue({ queue, screened, goalSize }: { queue: PlanJob[]; screened: boolean; goalSize: GoalSize | null }) {
  const [scope, setScopeState] = useState<Scope>(readScope)
  const setScope = (s: Scope) => {
    localStorage.setItem(SCOPE_KEY, s)
    setScopeState(s)
  }
  const scopes: [Scope, string][] = [['all', '전체 판정'], ['queue', `지원 큐 ${queue.length}`], ['star', '찜한 곳']]
  const folded = useContext(FoldedContext)
  return (
    <section aria-label="지원할 곳" className={folded ? 'pt-3' : 'scroll-mt-28 pt-9'}>
      <div className="flex flex-wrap items-center justify-between gap-2.5 pl-[10px]">
        {!folded && (
          <h2 className="text-[19px] sm:text-[22px] font-bold leading-8 tracking-[-0.22px] text-[#272727]">
            <Step n="③" />지원할 곳
          </h2>
        )}
        <div role="tablist" aria-label="범위" className="flex w-full sm:w-auto overflow-hidden rounded-2xl border border-(--color-border) bg-white">
          {scopes.map(([k, label]) => (
            <button
              key={k}
              type="button"
              role="tab"
              aria-selected={scope === k}
              onClick={() => setScope(k)}
              className={`flex-1 sm:flex-none h-[30px] whitespace-nowrap px-3 text-[13px] ${scope === k ? 'bg-(--color-navy) font-bold text-white' : 'text-[#444] hover:bg-hover-bg'}`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      {scope === 'queue' ? <QueueList queue={queue} screened={screened} /> : <VerdictBrowser scope={scope} goalSize={goalSize} />}
    </section>
  )
}

function QueueList({ queue, screened }: { queue: PlanJob[]; screened: boolean }) {
  const starred = queue.filter((q) => q.starred)
  const [view, setView] = useState<View>(starred.length ? 'star' : 'fit')
  const [open, setOpen] = useState<string | null>(null)
  const [all, setAll] = useState(false)
  const lists: Record<View, PlanJob[]> = {
    star: starred,
    fit: queue.filter((q) => !q.starred),
    high: queue.filter((q) => q.verdict?.band === 'high'),
  }
  const tabs: [View, string][] = [['star', '찜한 곳'], ['fit', '나에게 맞는 곳'], ...(screened ? [['high', "판정 '유력'만"] as [View, string]] : [])]
  const rows = all ? lists[view] : lists[view].slice(0, SHOW)
  const hidden = lists[view].length - rows.length

  return (
    <div>
      <div className="mt-3 flex flex-wrap items-center justify-end gap-2.5 pl-[10px]">
        <div role="tablist" className="flex w-full sm:w-auto rounded-2xl border border-(--color-border) bg-white p-0.5">
          {tabs.map(([k, label]) => (
            <button
              key={k}
              type="button"
              role="tab"
              aria-selected={view === k}
              onClick={() => setView(k)}
              className={`flex-1 sm:flex-none h-7 whitespace-nowrap rounded-[14px] px-2 sm:px-[13px] text-[12.5px] sm:text-[13px] font-medium ${
                view === k ? 'bg-[#272727] text-white' : 'text-[#666] hover:bg-hover-bg'
              }`}
            >
              {label} <span className="tabular-nums opacity-80">{lists[k].length}</span>
            </button>
          ))}
        </div>
      </div>
      <p className="mt-0.5 pl-[10px] text-sm sm:text-base leading-6 text-[#666]">
        찜한 곳은 마감 가까운 순, 맞춤 공고는 나에게 맞는 순(회사당 한 건){screened ? ' · 오른쪽은 지금 이력서로 본 서류 판정' : ''}. 이미 낸 곳은 빠져요.
      </p>
      <div className="mt-4 overflow-hidden rounded-xl border border-(--color-border)">
        {lists[view].length === 0 && (
          <p className="px-5 py-8 text-center text-sm text-[#666]">
            {view === 'star' ? '찜한 공고 중 아직 안 낸 곳이 없어요. 공고 상세에서 ☆ 를 눌러 담아 두세요.' : '보여 줄 공고가 없어요.'}
          </p>
        )}
        {rows.map((j) => (
          <QueueRow key={j.key} j={j} open={open === j.key} onToggle={() => setOpen(open === j.key ? null : j.key)} />
        ))}
        {hidden > 0 && (
          <button type="button" onClick={() => setAll(true)} className="block w-full border-t border-(--color-border-soft) bg-white p-3 text-center text-[13px] font-bold text-(--color-navy) hover:bg-hover-bg">
            {hidden}곳 더 보기 ▾
          </button>
        )}
        <a
          href="/me"
          onClick={onLinkClick('/me')}
          className="block border-t border-(--color-border-soft) bg-white p-3 text-center text-[13px] text-[#666] hover:text-[#272727]"
        >
          지원 기록 전체 보기 ›
        </a>
      </div>
    </div>
  )
}

export function QueueRow({ j, open, onToggle }: { j: PlanJob; open: boolean; onToggle: () => void }) {
  const urgent = ddayUrgent(j.always_open ? null : j.dday)
  const path = `/jobs/${j.key}`
  const meta = [j.company, j.size && j.size !== '미분류' ? SIZE_SHORT[j.size] ?? j.size : null, [j.region, j.district].filter(Boolean).join(' ')].filter(Boolean)
  const band = j.verdict ? BAND[j.verdict.band] : null
  const chips = j.starred || j.why.length > 0 || !!j.verdict?.reason
  return (
    <div className={`grid grid-cols-[44px_minmax(0,1fr)_auto] sm:grid-cols-[56px_40px_minmax(0,1fr)_96px_auto] items-center gap-x-2.5 sm:gap-x-3.5 gap-y-2 border-t border-(--color-border-soft) first:border-t-0 px-3.5 sm:px-[18px] py-3.5 ${urgent ? 'bg-(--color-accent-weak)' : 'bg-white'}`}>
      <div className="text-center tabular-nums">
        <span className={`block whitespace-nowrap ${j.dday != null && j.dday <= 0 && !j.always_open ? 'text-[13px]' : 'text-[15px]'} ${urgent ? 'font-extrabold text-(--color-accent)' : j.dday == null || j.always_open ? 'font-semibold text-[#999]' : 'font-extrabold text-[#272727]'}`}>
          {ddayLabel(j.always_open ? null : j.dday)}
        </span>
        {j.deadline && !j.always_open && <span className="block text-[11px] text-[#999]">{j.deadline.slice(5).replace('-', '/')}</span>}
      </div>
      <span className="hidden sm:grid place-items-center w-10 h-10 rounded-lg border border-(--color-border-soft) bg-white overflow-hidden">
        <CompanyMark name={j.company} logo={j.logo} size={28} />
      </span>
      <div className="min-w-0">
        <p className="truncate text-[13px] font-semibold text-[#272727]">{meta.join(' · ')}</p>
        <a href={path} onClick={onLinkClick(path)} className="block truncate text-[15px] font-medium text-[#272727] hover:underline underline-offset-2">
          {j.title}
        </a>
        {chips && <div className="mt-1.5 flex flex-wrap items-center gap-[5px]">
          {(j.starred || j.why.length > 0) && <span className="mr-0.5 text-xs text-[#999]">맞은 이유</span>}
          {j.starred && <Chip cls="bg-[#fff3cd] text-[#7a5a00]">★ 찜</Chip>}
          {j.why.slice(0, 3).map((w) => (
            <Chip key={w}>#{w}</Chip>
          ))}
          {j.verdict?.reason && <Chip cls="bg-[#f1f3f5] text-[#666]">{j.verdict.reason}</Chip>}
        </div>}
      </div>
      <div className="col-start-3 row-start-1 sm:col-start-auto sm:row-start-auto flex flex-col items-center gap-0.5 text-xs text-[#666]">
        {band ? (
          <>
            <b className={`inline-flex h-[26px] items-center rounded-[13px] px-2.5 text-[13px] ${band.cls}`}>{band.text}</b>
            {j.verdict!.band === 'none' ? null : j.verdict!.gap_count > 0 ? `빈칸 ${j.verdict!.gap_count}줄` : '빈칸 없음'}
          </>
        ) : (
          <span className="text-[#999]">판정 전</span>
        )}
      </div>
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className={`col-span-2 col-start-2 sm:col-span-1 sm:col-start-auto h-8 sm:h-[30px] rounded-2xl border px-3 text-[13px] font-medium whitespace-nowrap ${
          open ? 'border-(--color-navy) bg-(--color-navy) text-white' : 'border-(--color-navy) text-(--color-navy) hover:bg-[#f1f0f8]'
        }`}
      >
        지원 준비 {open ? '▴' : '▾'}
      </button>
      {open && <Prepare j={j} path={path} onClose={onToggle} />}
    </div>
  )
}

function Prepare({ j, path, onClose }: { j: PlanJob; path: string; onClose: () => void }) {
  const v = j.verdict
  return (
    <div className="col-span-full mt-1.5 grid gap-4 rounded-xl border border-(--color-navy) bg-white p-4 lg:grid-cols-3">
      <div>
        <h4 className="mb-1.5 text-[13px] font-bold text-(--color-navy)">1. 이 공고와 내 이력서</h4>
        {v ? (
          <ul className="space-y-1 text-[13px] text-[#272727]">
            <li>{v.label ?? '판정 보류'}</li>
            {v.gaps.map((g) => (
              <li key={g} className="text-[#666]">· 빈칸: {g}</li>
            ))}
            {v.gap_count > v.gaps.length && <li className="text-[#999]">외 {v.gap_count - v.gaps.length}줄</li>}
          </ul>
        ) : (
          <p className="text-[13px] text-[#666]">이력서를 저장하면 이 공고의 요건과 줄마다 견줘 드려요.</p>
        )}
        <a href={path} onClick={onLinkClick(path)} className="mt-2 inline-block text-[13px] font-bold text-(--color-navy) underline underline-offset-2">
          공고에서 줄마다 견주고 이력서 고치기 ›
        </a>
      </div>
      <div className="min-w-0">
        <h4 className="mb-1.5 text-[13px] font-bold text-(--color-navy)">2. 공고가 묻는 것</h4>
        <Asked jobKey={j.key} />
      </div>
      <div>
        <h4 className="mb-1.5 text-[13px] font-bold text-(--color-navy)">3. 내기</h4>
        {AUTO_APPLY ? (
          <AutoBox j={j} />
        ) : (
          <p className="text-[13px] leading-relaxed text-[#272727]">
            원문 지원 페이지가 새 창으로 열려요. 내고 돌아오면 '지원하셨나요?'를 물어 지원 기록에 담아 드려요. 이미 냈다면 바로 담아도 돼요.
          </p>
        )}
      </div>
      <div className="col-span-full flex flex-wrap items-center gap-2 border-t border-(--color-border-soft) pt-3">
        <a
          href={j.url}
          target="_blank"
          rel="noopener noreferrer"
          onClick={() => rememberLeave({ kind: 'job', refId: j.key, title: j.title, company: j.company, url: j.url })}
          className="inline-flex h-[30px] items-center rounded-2xl bg-(--color-navy) px-3 text-[13px] font-medium text-white"
        >
          원문 지원 페이지 열기 ↗
        </a>
        <ApplyButton kind="job" refId={j.key} title={j.title} company={j.company} url={j.url} />
        <button type="button" onClick={onClose} className="h-[30px] rounded-2xl border border-[#dcdcdc] px-3 text-[13px] text-[#666]">
          나중에
        </button>
        <small className="basis-full text-xs text-[#666]">직접 낼 때: 원문을 열고 낸 뒤 돌아오면 '지원하셨나요?'를 물어 지원 기록에 담아 드려요.</small>
      </div>
    </div>
  )
}

/** ③ 내기 — 이 공고의 자동 지원 방식과 상태. 사이트가 켜져 있으면 '자동으로 내기'·'채워만 두고 내가 제출'. */
function AutoBox({ j }: { j: PlanJob }) {
  const { data, act } = useAutoApply()
  const [msg, setMsg] = useState('')
  const on = !!data?.settings.sites[j.apply.group]
  const queued = data?.jobs.find((x) => x.job_key === j.key && x.status !== 'cancelled')
  const go = async (submit: boolean) => setMsg(await act(() => accountApi.autoEnqueue(j.key, submit)))
  if (queued) {
    return (
      <p className="rounded-[10px] bg-[#f1f0f8] p-3 text-[13px]">
        <b>자동 지원 대기열에 있어요</b> — ⑤ 자동 지원에서 상태를 볼 수 있어요.
      </p>
    )
  }
  return (
    <div className={`rounded-[10px] p-3 text-[13px] ${on ? 'bg-[#eaf7f0]' : 'bg-[#f1f3f5]'}`}>
      <b className="block">{on ? `✓ 자동 지원 가능 — ${j.apply.label}` : `${j.apply.label} — 자동 지원 꺼짐`}</b>
      {on ? (
        <>
          <span className="text-[#444]">내 PC 지원 도우미가 이름·연락처·이력서 PDF를 채우고, 처음 보는 문항은 멈춰서 물어요.</span>
          <span className="mt-2 flex flex-wrap gap-1.5">
            <button type="button" onClick={() => void go(true)} className="h-[30px] rounded-2xl bg-(--color-navy) px-3 text-[13px] font-medium text-white">자동으로 내기</button>
            <button type="button" onClick={() => void go(false)} className="h-[30px] rounded-2xl border border-(--color-navy) bg-white px-3 text-[13px] font-medium text-(--color-navy)">채워만 두고 내가 제출</button>
          </span>
        </>
      ) : (
        <span className="text-[#666]">
          {j.apply.risk === 'high' ? '약관상 계정 정지 위험이 높아요. ' : ''}⑤ 자동 지원 설정에서 켤 수 있어요.
        </span>
      )}
      {msg && <span className="mt-1 block text-xs text-[#c0392b]">{msg}</span>}
    </div>
  )
}

function Chip({ children, cls = 'bg-[#f1f0f8] text-(--color-navy)' }: { children: ReactNode; cls?: string }) {
  return <span className={`inline-flex h-[22px] items-center whitespace-nowrap rounded-[11px] px-2 text-xs font-medium ${cls}`}>{children}</span>
}

export function Step({ n }: { n: string }) {
  return (
    <span aria-hidden className="mr-2 inline-grid h-[22px] min-w-[22px] place-items-center rounded-full bg-[#272727] px-1 align-[3px] text-xs font-bold text-white">
      {n}
    </span>
  )
}
