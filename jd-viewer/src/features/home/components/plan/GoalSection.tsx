import { useContext, useState } from 'react'
import type { Band, GoalReport, GoalSize } from '../../../account/api'
import { FoldedContext } from './band'
import { useGoal } from '../../../account/hooks/useGoal'
import { AUTO_APPLY } from '../../../account/utils/autoApply'
import { Step } from './PlanQueue'

const SIZES: [GoalSize | null, string][] = [['대기업', '대기업'], ['중견기업', '중견'], ['중소기업', '스타트업·중소'], [null, '상관없음']]
const BAR: Record<Band, string> = { high: '#0f7b4a', mid: '#e09b4f', low: '#e7a5a5', none: '#ccc' }
const TEXT: Record<Band, string> = { high: '유력', mid: '보통', low: '어려움', none: '보류' }

/** ⑥ 목표까지 남은 길(시안 v5) — 목표 규모의 공고만 모아 지금 위치·막는 것·자주 비는 기술·요즘 묻는 것을 보이고,
 *  '무엇을 하면 몇 곳이 바뀌나'는 서버가 이력서에 한 줄을 더한 가정으로 그 공고들을 다시 판정한 숫자다. */
export function GoalSection() {
  const { goal, error, choose } = useGoal()
  const folded = useContext(FoldedContext)
  // 누른 목표는 서버 답을 기다리지 않고 바로 고른 것으로 보인다(답이 오면 그 목표의 보고서로 바뀐다)
  const [picking, setPicking] = useState<{ size: GoalSize | null } | null>(null)
  const shown = picking ? picking.size : (goal?.size ?? null)
  const pick = async (k: GoalSize | null) => {
    if (k === shown) return
    setPicking({ size: k })
    await choose(k)
    setPicking(null)
  }
  return (
    <section aria-label="목표까지 남은 길" className={folded ? 'pt-3' : 'scroll-mt-28 pt-9'}>
      {!folded && (
        <h2 className="pl-[10px] text-[19px] sm:text-[22px] font-bold leading-8 tracking-[-0.22px] text-[#272727]">
          <Step n={AUTO_APPLY ? '⑥' : '⑤'} />목표까지 남은 길
        </h2>
      )}
      <div className={`${folded ? '' : 'mt-3 border-2 border-(--color-navy)'} rounded-[14px] px-4 py-4 sm:px-[18px]`}>
        <div className="flex flex-wrap items-center gap-2">
          <b className="text-sm">내 목표</b>
          <span role="radiogroup" aria-label="목표 규모" className="inline-flex overflow-hidden rounded-[18px] border border-(--color-border)">
            {SIZES.map(([k, label]) => (
              <button
                key={label}
                type="button"
                role="radio"
                aria-checked={shown === k}
                onClick={() => void pick(k)}
                className={`h-[30px] px-3 text-[13px] ${shown === k ? 'bg-(--color-navy) font-bold text-white' : 'text-[#444]'}`}
              >
                {label}
              </button>
            ))}
          </span>
          {goal?.size && goal.n != null && (
            <span className="text-[12.5px] text-[#666]">· 모집 중 {goal.size} 공고 {goal.n.toLocaleString()}곳{goal.roles?.length ? ` · ${goal.roles.join('·')}` : ''}</span>
          )}
        </div>
        {error && <p className="mt-2 text-xs text-[#c0392b]" role="status">{error}</p>}
        {!goal || picking ? (
          <p className="mt-3 text-sm text-[#666]" role="status">{picking?.size ? `${picking.size} 공고를 모으는 중…` : '목표를 불러오는 중…'}</p>
        ) : !goal.size ? (
          <p className="mt-3 text-sm text-[#666]">가고 싶은 곳의 규모를 고르면, 그곳 공고만 모아 무엇이 막는지와 무엇을 하면 몇 곳이 바뀌는지 보여 드려요.</p>
        ) : (
          <Report g={goal} />
        )}
      </div>
    </section>
  )
}

function Report({ g }: { g: GoalReport }) {
  const pos = g.position!
  const total = Object.values(pos).reduce((a, b) => a + b, 0) || 1
  const steps = [
    <Card key="pos" n={1} title="지금 위치">
      <div className="text-[22px] font-extrabold tabular-nums">
        {(pos.high + pos.mid).toLocaleString()}
        <small className="ml-1 text-xs font-normal text-[#666]">/ {total.toLocaleString()}곳 유력·보통</small>
      </div>
      <div className="my-2 flex h-2 overflow-hidden rounded bg-[#eee]">
        {(['high', 'mid', 'low', 'none'] as Band[]).map((b) => (
          <i key={b} style={{ width: `${(pos[b] / total) * 100}%`, background: BAR[b] }} />
        ))}
      </div>
      <p className="text-[12.5px] text-[#444]">{(['high', 'mid', 'low'] as Band[]).map((b) => `${TEXT[b]} ${pos[b].toLocaleString()}`).join(' · ')}</p>
    </Card>,
    <Card key="block" n={2} title="무엇이 막나">
      <Lines rows={(g.blockers ?? []).map((b) => [b.n, b.label, b.fixed ? (b.code === 'role' ? '목록에서 빼요' : '기술로 못 바꿈') : null])} />
    </Card>,
    <Card key="gaps" n={3} title="자주 비는 것">
      <Lines rows={(g.gaps ?? []).map((x) => [x.n, x.stack, null])} empty="빈칸이 거의 없어요" />
    </Card>,
    <Card key="asks" n={4} title={`요즘 ${g.size}이 묻는 것`}>
      <Lines rows={(g.asks ?? []).filter((a) => a.share != null).map((a) => [`${a.share}%`, a.label, null])} />
    </Card>,
    <Card key="todo" n={5} title="그래서 할 일">
      <ol className="space-y-1 text-[12.5px] leading-relaxed">
        <li>① {g.sims?.options[0]?.title ?? '빈칸 상위를 묶은 프로젝트'} 1개</li>
        <li>② 이력서에 수치로 적기</li>
        {(g.asks ?? []).some((a) => a.label.startsWith('코딩') && (a.share ?? 0) >= 10) && <li>③ 코딩테스트 주 3문제</li>}
        {g.sims && g.sims.options[2]?.delta.mid === 0 && g.sims.options[2]?.delta.high === 0 && <li>④ 자격증은 나중에(판정 영향 0)</li>}
      </ol>
    </Card>,
  ]
  return (
    <>
      <div className="mt-4 grid gap-x-2.5 gap-y-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">{steps}</div>
      <h4 className="mt-5 text-[15px] font-bold">
        무엇을 하면 몇 곳이 바뀌나{' '}
        <small className="text-[12.5px] font-normal text-[#666]">— 이력서에 한 줄을 더했다고 치고 {total.toLocaleString()}곳을 실제로 다시 판정</small>
      </h4>
      {g.sims_status === 'running' || (!g.sims && g.sims_status !== 'failed') ? (
        <p className="mt-2 text-[13px] text-[#666]" role="status">다시 판정하는 중이에요(몇 초)…</p>
      ) : !g.sims ? (
        <p className="mt-2 text-[13px] text-[#c0392b]">다시 판정하지 못했어요. 목표를 다시 골라 보세요.</p>
      ) : (
        <div className="mt-2 grid gap-2.5 md:grid-cols-3">
          {g.sims.options.map((o, i) => {
            const zero = o.delta.mid === 0 && o.delta.high === 0
            return (
              <div key={o.key} className={`rounded-xl border px-3.5 py-3 ${i === 0 ? 'border-[#0f7b4a] bg-[#f3fbf7]' : 'border-(--color-border)'}`}>
                <b className="text-[13.5px]">{i === 0 ? `추천 · ${o.title}` : o.title}</b>
                <p className="mt-1 text-[12.5px] leading-relaxed text-[#666]">{o.body}</p>
                <p className={`mt-1.5 text-[19px] font-extrabold ${zero ? 'text-[#999]' : 'text-[#0f7b4a]'}`}>
                  {zero ? '변화 없음' : [o.delta.mid ? `보통 ${sign(o.delta.mid)}` : null, o.delta.high ? `유력 ${sign(o.delta.high)}` : null].filter(Boolean).join(' · ')}
                  {i === 1 && !zero ? ' 더' : ''}
                </p>
              </div>
            )
          })}
        </div>
      )}
      <p className="mt-3 text-[11.5px] text-[#999]">
        근거: 모집 중 {g.size} 공고 {g.n?.toLocaleString()}곳(내 직군 {g.n_mine?.toLocaleString()}곳)의 판정과 자격·우대·주요 업무 문구 {g.n_texts?.toLocaleString()}건 · 다시 판정은 같은 판정기.
      </p>
    </>
  )
}

const sign = (n: number) => (n > 0 ? `+${n}` : String(n))

function Card({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return (
    <div className="relative min-w-0 rounded-xl border border-(--color-border) bg-white px-3 pb-3 pt-4">
      <span className="absolute -top-2.5 left-3 grid h-5 w-5 place-items-center rounded-full bg-(--color-navy) text-[11.5px] font-bold text-white">{n}</span>
      <h5 className="mb-2 text-[13px] font-bold text-(--color-navy)">{title}</h5>
      {children}
    </div>
  )
}

function Lines({ rows, empty }: { rows: [number | string, string, string | null][]; empty?: string }) {
  if (!rows.length) return <p className="text-[12.5px] text-[#999]">{empty ?? '없어요'}</p>
  return (
    <ul className="space-y-0.5 text-[12.5px] leading-relaxed">
      {rows.map(([n, label, pill]) => (
        <li key={label}>
          <b className="mr-1.5 inline-block min-w-[30px] text-right tabular-nums">{typeof n === 'number' ? n.toLocaleString() : n}</b>
          {label}
          {pill && <span className="ml-1 whitespace-nowrap rounded-[10px] bg-[#f1f0f8] px-1.5 text-[11px] font-bold text-(--color-navy)">{pill}</span>}
        </li>
      ))}
    </ul>
  )
}
