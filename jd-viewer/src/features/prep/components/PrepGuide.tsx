// 취업후기 › 전형별 준비 — 처음 보는 전형 단계(코딩테스트·과제·컬처핏 인터뷰…)를 하나씩.
//
// 왼쪽: 갈래 목록(후기 수). 오른쪽: 고른 갈래 하나 — 뜻·진행 방식 → 왜 조심해야 하나(탈락 이유·후기의
// 탈락 기록) → 어떻게 준비하나(언제 무엇을 + 팁) → 누구에게 배우나(강사·유튜버·저자) → 후기에서는
// (형식·받은 질문·해 주는 말) → 더 찾아보기(공개 자료). 한 번에 하나만 펼친다 — 열네 갈래를
// 한 장에 늘어놓으면 읽을 수 없다. 고른 갈래는 주소(?stage=)에 남아 공고 상세에서 바로 들어온다.
import { useEffect, type ReactNode } from 'react'
import { Loader } from '../../../components/ui'
import { onLinkClick, useRoute, useSetQuery } from '../../../utils/navigation'
import { paths } from '../../../utils/urls'
import { useAsync } from '../../careers/hooks/useAsync'
import type { Voice } from '../../careers/api'
import { fetchPrepStats, type PrepResource, type StageGuide, type StageKey, type StageStats, type Teacher } from '../api'
import { useStageGuide } from '../hooks/useStageGuide'

const TYPE_LABEL: Record<PrepResource['type'], string> = {
  official: '공식',
  youtube: '유튜브',
  academy: '학원·강사',
  blog: '기술 블로그',
}

const TEACHER_LABEL: Record<Teacher['type'], string> = {
  youtube: '유튜브',
  book: '책',
  course: '온라인 강의',
  academy: '학원 강사',
  coach: '면접 코치',
}

export function PrepGuide() {
  const guide = useStageGuide()
  const stats = useAsync((s) => fetchPrepStats(s), 'prep')
  const { query } = useRoute()
  const setQuery = useSetQuery()

  const order = guide?.order ?? []
  const asked = query.get('stage') as StageKey | null
  const key: StageKey | undefined = asked && order.includes(asked) ? asked : order[0]

  const ready = !!guide
  useEffect(() => {
    // 공고 상세에서 갈래를 들고 들어오면 목록이 아니라 그 내용부터 보이게(원고가 온 뒤에야 자리가 생긴다).
    if (asked && ready) document.getElementById('prep-stage')?.scrollIntoView({ block: 'start' })
  }, [asked, ready])

  if (!guide) return <Loader label="준비 팁 여는 중…" />
  const g = key ? guide.stages[key] : undefined
  const s = key ? stats.data?.stages[key] : undefined

  return (
    <div className="lg:grid lg:grid-cols-[220px_1fr] lg:gap-12">
      <nav aria-label="전형 갈래" className="lg:sticky lg:top-4 self-start">
        <p className="text-sm leading-[21px] text-[#474747]">
          공고의 채용 전형에 나오는 단계들이에요. 처음 보는 단계가 있으면 골라 보세요.
        </p>
        <ul className="mt-4 flex lg:flex-col flex-wrap gap-x-4 gap-y-0 border-t border-[#eef1f3]">
          {order.map((k) => {
            const on = k === key
            const n = stats.data?.stages[k]?.n
            return (
              <li key={k} className="lg:border-b lg:border-[#eef1f3]">
                <button
                  type="button"
                  onClick={() => setQuery('stage', k)}
                  aria-current={on ? 'true' : undefined}
                  className={
                    'w-full flex items-baseline justify-between gap-3 py-[10px] text-left text-[15px] ' +
                    (on ? 'font-bold text-(--color-accent)' : 'text-[#272727] hover:text-(--color-accent)')
                  }
                >
                  <span>{guide.stages[k].name}</span>
                  {n ? <span className="text-[13px] font-normal tabular-nums text-[#767676]">후기 {n.toLocaleString()}</span> : null}
                </button>
              </li>
            )
          })}
        </ul>
      </nav>

      {g && key && (
        <article id="prep-stage" className="mt-10 lg:mt-0 min-w-0 scroll-mt-4">
          <StageBody g={g} s={s} statsError={stats.error} />
        </article>
      )}
    </div>
  )
}

function StageBody({ g, s, statsError }: { g: StageGuide; s: StageStats | undefined; statsError: string | null }) {
  return (
    <>
      <h2 className="text-[24px] font-bold leading-[34px] tracking-[-0.4px] text-[#272727]">{g.name}</h2>
      {g.aka.length > 0 && (
        <p className="mt-1 text-sm text-[#767676]">
          <span className="mr-2">공고에 적히는 이름</span>
          <span className="text-[#474747]">{g.aka.join(' · ')}</span>
        </p>
      )}
      <p className="mt-4 text-base leading-[26px] text-[#272727]">{g.what}</p>

      <Part title="어떻게 진행되나">
        <Bullets xs={g.how} />
      </Part>

      <Part
        title="왜 조심해야 하나"
        note={s && s.fails > 0 ? `취업후기에서 이 단계에서 떨어졌다고 적은 지원 기록이 ${s.fails.toLocaleString()}건 있어요.` : undefined}
      >
        <ol className="flex flex-col">
          {g.pitfalls.map((p, i) => (
            <li key={i} className="grid grid-cols-[2.25rem_1fr] gap-x-2 py-3 border-b border-[#eef1f3] last:border-b-0">
              <span className="pt-px text-[15px] font-bold tabular-nums text-(--color-accent)">{String(i + 1).padStart(2, '0')}</span>
              <div className="min-w-0">
                <div className="text-[15px] font-semibold leading-6 text-[#272727]">{p.point}</div>
                <p className="mt-0.5 text-[15px] leading-6 text-[#474747]">
                  {p.detail}
                  {p.source && (
                    <a href={p.source} target="_blank" rel="noopener noreferrer" className="ml-1.5 text-sm text-[#767676] underline underline-offset-2 hover:text-[#272727]">
                      출처
                    </a>
                  )}
                </p>
              </div>
            </li>
          ))}
        </ol>
        {s && s.fail_reasons.length > 0 && (
          <div className="mt-6">
            <h4 className="text-sm font-medium text-[#474747]">떨어진 사람이 꼽은 이유</h4>
            <div className="mt-2">
              <Voices xs={s.fail_reasons} />
            </div>
          </div>
        )}
      </Part>

      <Part title="어떻게 준비하나">
        {g.plan.length > 0 && (
          <dl className="flex flex-col">
            {g.plan.map((p, i) => (
              <div key={i} className="grid grid-cols-[6.5rem_1fr] gap-x-4 py-3 border-b border-[#eef1f3]">
                <dt className="text-[15px] font-semibold leading-6 text-[#272727]">{p.when}</dt>
                <dd className="text-[15px] leading-6 text-[#272727]">{p.do}</dd>
              </div>
            ))}
          </dl>
        )}
        {g.tips.length > 0 && (
          <div className="mt-6">
            <h4 className="text-sm font-medium text-[#474747]">이렇게 하면 덜 흔들려요</h4>
            <div className="mt-2">
              <Bullets xs={g.tips} />
            </div>
          </div>
        )}
      </Part>

      {g.teachers && g.teachers.length > 0 && (
        <Part title="누구에게 배우나" note="공개 활동으로 확인한 강사·유튜버·저자예요. 유료 강의는 이름만 적고 링크는 무료 자료로 걸었어요.">
          <ul className="flex flex-col">
            {g.teachers.map((t) => (
              <li key={t.name} className="py-4 border-b border-[#eef1f3] last:border-b-0">
                <div className="flex flex-wrap items-baseline gap-x-2">
                  <span className="text-base font-semibold text-[#272727]">{t.name}</span>
                  <span className="text-[13px] text-[#767676]">
                    {[TEACHER_LABEL[t.type], t.active && `최근 활동 ${t.active}`].filter(Boolean).join(' · ')}
                  </span>
                </div>
                <p className="mt-1 text-[15px] leading-6 text-[#272727]">{t.known_for}</p>
                <p className="mt-0.5 text-sm leading-[22px] text-[#474747]">{t.why}</p>
                <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-sm">
                  {t.free.map((f) => (
                    <a key={f.url} href={f.url} target="_blank" rel="noopener noreferrer" className="text-[#272727] underline underline-offset-2 hover:text-(--color-accent)">
                      {f.title}
                    </a>
                  ))}
                  {t.paid && <span className="text-[#767676]">{t.paid}</span>}
                </div>
              </li>
            ))}
          </ul>
        </Part>
      )}

      {g.tests && g.tests.length > 0 && (
        <Part title="그룹별 시험" note="공식 안내에서 확인한 기본 정보예요. 해마다 바뀌니 지원 전에 공식 공지를 다시 보세요.">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[560px] text-left text-sm leading-[21px]">
              <thead>
                <tr className="border-b border-[#272727] text-[#474747]">
                  <th className="py-2 pr-4 font-medium">시험</th>
                  <th className="py-2 pr-4 font-medium">영역</th>
                  <th className="py-2 font-medium">방식</th>
                </tr>
              </thead>
              <tbody>
                {g.tests.map((t) => (
                  <tr key={t.name} className="border-b border-[#eef1f3] align-top">
                    <td className="py-2.5 pr-4 text-[#272727]">
                      <a href={t.source} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2 hover:text-(--color-accent)">
                        {t.name}
                      </a>
                      <div className="text-[13px] text-[#767676]">{t.group}</div>
                    </td>
                    <td className="py-2.5 pr-4 text-[#474747]">{t.areas}</td>
                    <td className="py-2.5 text-[#474747]">{t.format}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Part>
      )}

      <Part
        title="후기에서는"
        note={s ? `취업후기 경험담 중 ${s.n.toLocaleString()}건이 이 단계를 말했어요.` : undefined}
      >
        {statsError && !s ? (
          <p className="text-sm text-[#767676]">후기 숫자를 못 읽었어요 — 뷰어 API(/api/careers/prep)가 필요해요.</p>
        ) : !s || s.n === 0 ? (
          <p className="text-sm text-[#767676]">아직 이 단계를 말한 후기가 없어요.</p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-x-10 gap-y-8">
            {s.formats.length > 0 && (
              <Sub title="이렇게 봤어요">
                <Bullets xs={s.formats.slice(0, 8).map((f) => f[0])} small />
              </Sub>
            )}
            {s.questions.length > 0 && (
              <Sub title="받은 질문">
                <Bullets xs={s.questions.slice(0, 8).map((q) => q[0])} small />
              </Sub>
            )}
            {s.advice.length > 0 && (
              <Sub title="겪은 사람이 해 주는 말" wide>
                <Voices xs={s.advice} />
              </Sub>
            )}
          </div>
        )}
      </Part>

      {g.resources && g.resources.length > 0 && (
        <Part title="더 찾아보기" note="공개된 자료의 링크와 우리가 쓴 한 줄 요약이에요.">
          <ul className="flex flex-col">
            {g.resources.map((r) => (
              <li key={r.url} className="py-3 border-b border-[#eef1f3] last:border-b-0">
                <a href={r.url} target="_blank" rel="noopener noreferrer" className="text-[15px] leading-6 text-[#272727] underline-offset-2 hover:underline">
                  {r.title}
                </a>
                <div className="mt-0.5 text-sm leading-[21px] text-[#474747]">{r.summary}</div>
                <div className="mt-0.5 text-[13px] text-[#767676]">
                  {[r.source, TYPE_LABEL[r.type], r.date].filter(Boolean).join(' · ')}
                </div>
              </li>
            ))}
          </ul>
        </Part>
      )}
    </>
  )
}

function Part({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <section className="mt-10">
      <h3 className="text-[17px] font-bold leading-[25px] text-[#272727] pb-2.5 mb-3 border-b border-[#272727]">{title}</h3>
      {note && <p className="-mt-1 mb-3 text-sm text-[#767676]">{note}</p>}
      {children}
    </section>
  )
}

function Sub({ title, wide, children }: { title: string; wide?: boolean; children: ReactNode }) {
  return (
    <div className={wide ? 'md:col-span-2' : ''}>
      <h4 className="text-sm font-medium text-[#474747]">{title}</h4>
      <div className="mt-2">{children}</div>
    </div>
  )
}

function Bullets({ xs, small }: { xs: string[]; small?: boolean }) {
  return (
    <ul className={'flex flex-col gap-1.5 ' + (small ? 'text-sm leading-[22px]' : 'text-[15px] leading-6') + ' text-[#272727]'}>
      {xs.map((x, i) => (
        <li key={i} className="flex gap-2">
          <span aria-hidden className="shrink-0 text-[#767676]">
            –
          </span>
          <span className="min-w-0">{x}</span>
        </li>
      ))}
    </ul>
  )
}

function Voices({ xs }: { xs: Voice[] }) {
  return (
    <ul className="flex flex-col gap-1.5 text-sm leading-[22px]">
      {xs.map((v, i) => {
        const to = paths.careersStory(v.id)
        return (
          <li key={i} className="flex gap-2">
            <span aria-hidden className="shrink-0 text-[#767676]">
              –
            </span>
            <a href={to} onClick={onLinkClick(to)} className="min-w-0 text-[#272727] hover:text-(--color-accent)">
              {v.t}
              <span className="ml-1.5 text-[#767676]">{[v.company, v.year].filter(Boolean).join(' · ')}</span>
            </a>
          </li>
        )
      })}
    </ul>
  )
}
