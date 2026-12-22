import { Component, Fragment, useState, type ReactNode } from 'react'
import type { RoleLine, RolePay, RoleReading, RoleResource, RoleSource } from '../hooks/useRoleReading'
import { plainRole, roleTokens, type RoleToken } from '../utils/roleText'

// 공고 한 줄씩 읽기 — 읽는 순서를 세 겹으로 둔다(가독성 설계, 2026-11-23).
//  ① 공고 줄 + 바로 밑에 늘 보이는 한 줄 답(short) — 공고만 훑어도 뜻이 잡힌다
//  ② 누르면: 왜 필요한가 → 흐름(그림) → 실제로는 → 어디까지 (답 → 이유 → 그림 → 사례 → 기준)
//  ③ 예시·코드는 그 안에서 한 번 더 접는다
// 근거는 글 속 작은 번호(누르면 원문)로만 — 배지를 문장마다 붙이면 읽는 흐름이 끊긴다. 근거 없는 판단만 회색 '추론'
// (노랑은 목록·홈의 '직무 풀이' 표시(형광펜 B)만 뜻한다 — R3 결정, R4 #19).

const SRC_KIND: Record<RoleSource['kind'], string> = {
  company: '회사 발표',
  posting: '공고',
  news: '기사',
  reference: '참고 문서',
  community: '커뮤니티',
}

/** 칩·출처 번호 바로 뒤의 문장부호 — 줄 끝에서 떨어져 "." 만 다음 줄에 남지 않게 같이 묶는다. */
const GLUE = /^\s*[.,)\]·:;!?…。、]+/

/** [n]·{추론}·**굵게** 를 그린다. 글이 문자열이 아니어도 던지지 않는다(roleTokens 가 빈 목록). */
export function RichText({ text, sources }: { text: unknown; sources: RoleSource[] }) {
  const toks: RoleToken[] = roleTokens(text).map((t) => ({ ...t }))
  const out: ReactNode[] = []
  toks.forEach((t, i) => {
    let el: ReactNode
    if (t.kind === 'bold')
      el = (
        <b key={i} className="font-semibold text-[#272727]">
          {t.text}
        </b>
      )
    else if (t.kind === 'guess')
      el = (
        <span key={i} className="ml-1 inline-block rounded-full border border-[#cfd5dc] bg-[#f3f5f7] px-1.5 text-[11px] font-bold leading-[16px] text-[#4a5563] align-[1px]" title="공개 근거 없이 정리한 판단">
          추론
        </span>
      )
    else if (t.kind === 'ref') {
      const s = sources.find((x) => x.n === t.n)
      el = (
        <a
          key={i}
          href={s?.url}
          target="_blank"
          rel="noopener noreferrer"
          title={s ? `${s.n}. ${s.title}${s.date ? ` (${s.date})` : ''}` : undefined}
          className="relative -top-[0.45em] ml-px text-[10px] font-semibold leading-none text-[#3657c8] no-underline hover:underline"
        >
          {toks[i - 1]?.kind === 'ref' ? `,${t.n}` : t.n}
        </a>
      )
    } else el = <Fragment key={i}>{t.text}</Fragment>
    const next = toks[i + 1]
    if (t.kind !== 'text' && next?.kind === 'text') {
      const m = next.text.match(GLUE)
      if (m) {
        next.text = next.text.slice(m[0].length)
        el = (
          <span key={i} className="whitespace-nowrap">
            {el}
            {m[0].trim()}
          </span>
        )
      }
    }
    out.push(el)
  })
  return <>{out}</>
}

/** 풀이 한 덩어리가 깨져도 화면 전체가 하얗게 죽지 않게 — 그 덩어리만 비운다. */
export class ReadingBoundary extends Component<{ children: ReactNode }, { err: boolean }> {
  state = { err: false }
  static getDerivedStateFromError() {
    return { err: true }
  }
  componentDidCatch(e: unknown) {
    console.warn('[role-reading] 풀이를 그리다 멈췄다 — 이 칸만 숨긴다', e)
  }
  render() {
    return this.state.err ? null : this.props.children
  }
}

/** 공고 본문 맨 위 — 답부터. */
export function RoleSummary({ r, allOpen, onToggleAll, shown = r.lines.length }: { r: RoleReading; allOpen: boolean; onToggleAll: () => void; shown?: number }) {
  const rows: [string, string][] = [
    ['무엇을', r.tldr.what],
    ['어떤 환경', r.tldr.env],
    ['한마디로', r.tldr.oneline],
  ]
  return (
    <section className="rounded-2xl border border-[#dbe5ff] bg-[#f5f8ff] px-6 py-5 break-keep [overflow-wrap:anywhere]">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <h3 className="text-[17px] font-bold text-[#272727]">이 자리, 30초 요약</h3>
        <span className="text-[13px] text-[#777]">
          공고 줄마다 풀이 {shown}개 · 출처 {r.sources.length}곳 · <span className="whitespace-nowrap">{r.researched_at} 조사</span>
        </span>
        <button
          type="button"
          onClick={onToggleAll}
          className="ml-auto h-8 rounded-lg border border-[#c9d6f5] bg-white px-3 text-[13px] font-medium text-[#272727] hover:border-hover-line"
        >
          {allOpen ? '풀이 모두 접기' : '풀이 모두 펼치기'}
        </button>
      </div>
      <dl className="mt-3 grid grid-cols-[76px_1fr] gap-x-4 gap-y-2 text-[15px] leading-[24px] text-[#474747] max-sm:grid-cols-1 max-sm:gap-y-0.5">
        {rows.map(([k, v]) => (
          <Fragment key={k}>
            <dt className="pt-px text-[13px] font-semibold text-[#777] max-sm:mt-2">{k}</dt>
            <dd>
              <RichText text={v} sources={r.sources} />
            </dd>
          </Fragment>
        ))}
      </dl>
    </section>
  )
}

/** 공고 줄 하나 밑 — 늘 보이는 한 줄 + 펼치면 풀이. */
export function RoleLineNote({ line, sources, resources = [], open, onToggle, inFold = false }: { line: RoleLine; sources: RoleSource[]; resources?: RoleResource[]; open: boolean; onToggle: () => void; inFold?: boolean }) {
  return (
    // 폰에서는 공고 번호 칸(2.25rem + gap 0.5rem = 44px)을 벗어나 풀이가 화면 폭을 다 쓴다(R4 #1·#2)
    <div className={'mt-2 break-keep [overflow-wrap:anywhere]' + (inFold ? '' : ' max-sm:-ml-11')}>
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className="group flex w-full flex-wrap items-start gap-x-2 gap-y-0.5 rounded-lg px-2.5 py-1.5 -mx-2.5 text-left hover:bg-[#f5f8ff]"
      >
        <span className="mt-[3px] shrink-0 rounded bg-[#e7edff] px-1.5 text-[11px] font-bold leading-[18px] text-[#3657c8]">풀이</span>
        <span className="min-w-0 flex-1 text-[14.5px] leading-[22px] text-[#474747]">
          <RichText text={line.short} sources={sources} />
        </span>
        <span className="shrink-0 whitespace-nowrap text-[13px] leading-[22px] text-[#6b6b6b] group-hover:text-[#3657c8] max-sm:basis-full max-sm:pl-[38px] max-sm:text-[12.5px] max-sm:leading-[18px]">
          {open ? '접기 ▴' : '자세히 ▾'}
        </span>
      </button>
      {open && (
        <ReadingBoundary>
          <LineDetail line={line} sources={sources} resources={resources} />
        </ReadingBoundary>
      )}
    </div>
  )
}

/** 공고 문장과 맞춰 넣지 못한 풀이 — 같은 자리가 다른 사이트에 다른 줄 나눔으로 올라와 원문 줄에 못 붙은 것.
 *  버리지 않고 절 끝에 접어 둔다(R4 #4). "풀이 모두 펼치기" 를 누르면 같이 펼친다. */
export function RoleUnplacedFold({
  lines,
  sources,
  resources,
  isOpen,
  onToggle,
  forceOpen,
}: {
  lines: RoleLine[]
  sources: RoleSource[]
  resources?: RoleResource[]
  isOpen: (l: RoleLine) => boolean
  onToggle: (l: RoleLine) => void
  forceOpen: boolean
}) {
  const [open, setOpen] = useState(false)
  if (!lines.length) return null
  const shown = open || forceOpen
  return (
    <div className="mt-3 rounded-xl border border-dashed border-[#d5dce3] bg-[#fafbfc] px-4 py-2.5 break-keep [overflow-wrap:anywhere]">
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={shown} className="flex w-full items-center gap-2 text-left text-[13.5px] font-semibold text-[#474747] hover:text-[#3657c8]">
        <span className="flex-1">공고 문장과 맞춰 넣지 못한 풀이 {lines.length}개</span>
        <span className="text-[12.5px] font-normal text-[#6b6b6b]">{shown ? '접기 ▴' : '보기 ▾'}</span>
      </button>
      {shown && (
        <ul className="mt-1 divide-y divide-[#eef1f3]">
          {lines.map((l, i) => (
            <li key={i} className="py-2.5">
              <div className="text-[14px] leading-[22px] text-[#666]">{l.quote}</div>
              <RoleLineNote line={l} sources={sources} resources={resources} open={isOpen(l)} onToggle={() => onToggle(l)} inFold />
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function Label({ children }: { children: React.ReactNode }) {
  return <div className="pt-[2px] text-[13px] font-semibold text-[#777]">{children}</div>
}

export function LineDetail({ line, sources, resources, examplesOpen = false }: { line: RoleLine; sources: RoleSource[]; resources: RoleResource[]; examplesOpen?: boolean }) {
  const study = (line.study || []).map((id) => resources.find((x) => x.id === id)).filter((x): x is RoleResource => !!x)
  const t = (s: unknown) => <RichText text={s} sources={sources} />
  return (
    <div className="mt-2 rounded-xl border border-[#e2e8ec] bg-white px-5 py-4 text-[15px] leading-[25px] text-[#3a3a3a] break-keep [overflow-wrap:anywhere] max-sm:rounded-lg max-sm:px-3.5 max-sm:py-3">
      <div className="grid grid-cols-[92px_minmax(0,1fr)] gap-x-4 gap-y-4 max-sm:grid-cols-1 max-sm:gap-y-1 [&>*]:min-w-0">
        <Label>왜 필요한가</Label>
        <div>{t(line.why)}</div>

        {line.flows && line.flows.length > 0 && (
          <>
            <Label>흐름</Label>
            <div className="space-y-3">
              {line.flows.map((f, fi) => (
                <div key={fi}>
                  {f.caption && <div className="mb-1.5 text-[13px] text-[#666]">{t(f.caption)}</div>}
                  {/* 화살표는 다음 칸과 같이 다닌다 — 줄 끝에 "→" 만 남지 않고, 폰에서는 아래(↓)를 가리킨다 */}
                  <ol className="flex flex-wrap items-stretch gap-x-1.5 gap-y-2 max-sm:flex-col max-sm:gap-y-1">
                    {f.steps.map((s, si) => {
                      const [name, ...rest] = s.split(' · ')
                      const desc = rest.join(' · ')
                      const mine = f.mine_from != null && si >= f.mine_from
                      return (
                        <li key={si} className="flex items-center gap-1.5 max-sm:flex-col max-sm:items-start max-sm:gap-1">
                          {si > 0 && (
                            <span className="text-[#767676] max-sm:pl-3 max-sm:leading-[16px]" aria-hidden>
                              <span className="max-sm:hidden">→</span>
                              <span className="sm:hidden">↓</span>
                            </span>
                          )}
                          <span className={'rounded-lg border px-2.5 py-1 text-[13.5px] leading-[19px] max-sm:w-full ' + (mine ? 'border-[#b9cdf7] bg-[#eef3ff]' : 'border-[#e2e8ec] bg-[#f7f9fa]')}>
                            <b className="font-semibold">{t(name)}</b>
                            {desc && <span className="block text-[12px] text-[#666]">{t(desc)}</span>}
                          </span>
                        </li>
                      )
                    })}
                  </ol>
                  {f.mine_from != null && <div className="mt-1 text-[12px] text-[#777]">파란 칸이 이 자리가 맡는 부분</div>}
                </div>
              ))}
            </div>
          </>
        )}

        {line.actually && (line.actually.intro || line.actually.items.length > 0) && (
          <>
            <Label>실제로는</Label>
            <div>
              {line.actually.intro && <p className="mb-1.5 text-[14px] text-[#666]">{t(line.actually.intro)}</p>}
              <ol className="space-y-1.5">
                {line.actually.items.map((it, i) => (
                  <li key={i} className="grid grid-cols-[20px_1fr] gap-1">
                    <span className="text-[13px] font-bold tabular-nums text-[#3657c8]">{i + 1}</span>
                    <span>{t(it)}</span>
                  </li>
                ))}
              </ol>
            </div>
          </>
        )}

        {typeof line.level === 'string' ? (
          <>
            <Label>필요한 수준</Label>
            <div>
              <span className="inline-block rounded-full bg-[#eef3ff] px-2.5 py-0.5 text-[13px] font-semibold leading-[20px] text-[#3657c8]">{plainRole(line.level)}</span>
            </div>
          </>
        ) : line.level && (
          <>
            <Label>필요한 수준</Label>
            <div className="grid grid-cols-3 gap-2 max-sm:grid-cols-1">
              {(
                [
                  ['기본', line.level.basic, false],
                  ['실무', line.level.work, false],
                  ['이 팀 수준', line.level.team, true],
                ] as const
              ).map(([k, v, top]) => (
                <div key={k} className={'rounded-lg px-3 py-2 text-[13.5px] leading-[20px] ' + (top ? 'bg-[#eef3ff] ring-1 ring-[#b9cdf7]' : 'bg-[#f7f9fa]')}>
                  <div className="mb-0.5 text-[12px] font-bold text-[#272727]">{k}</div>
                  {t(v)}
                </div>
              ))}
            </div>
          </>
        )}

        {line.examples && line.examples.length > 0 && (
          <>
            <Label>예시</Label>
            <div className="space-y-2">
              {line.examples.map((ex, i) => (
                <Example key={i} ex={ex} sources={sources} defaultOpen={examplesOpen} />
              ))}
            </div>
          </>
        )}

        {line.how_far && (
          <>
            <Label>어디까지</Label>
            <div className="rounded-lg bg-[#f7f9fa] px-3 py-2">{t(line.how_far)}</div>
          </>
        )}

        {study.length > 0 && (
          <>
            <Label>공부할 것</Label>
            <div className="space-y-2">
              {study.map((x) => (
                <ResourceCard key={x.id} x={x} compact />
              ))}
            </div>
          </>
        )}
      </div>
    </div>
  )
}

function Example({ ex, sources, defaultOpen = false }: { ex: NonNullable<RoleLine['examples']>[number]; sources: RoleSource[]; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen)
  return (
    <div className="rounded-lg border border-[#e2e8ec]">
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} className="flex w-full items-start gap-2 px-3 py-2 text-left text-[14px] font-semibold text-[#272727] hover:bg-hover-bg">
        {ex.code && ex.lang && <span className="mt-[3px] shrink-0 rounded bg-[#272727] px-1.5 text-[10.5px] font-bold leading-[17px] text-white">{ex.lang}</span>}
        <span className="min-w-0 flex-1">
          <RichText text={ex.title} sources={sources} />
        </span>
        <span className={'mt-[3px] text-[12px] text-[#999] ' + (open ? 'rotate-180' : '')} aria-hidden>
          ▾
        </span>
      </button>
      {open && (
        <div className="border-t border-[#e2e8ec] px-3 py-2.5 text-[14px] leading-[23px]">
          {ex.body && <RichText text={ex.body} sources={sources} />}
          {ex.code && <pre className={(ex.body ? 'mt-2 ' : '') + 'overflow-x-auto rounded-lg bg-[#0f172a] px-3 py-2.5 text-[12.5px] leading-[19px] text-[#e2e8f0] [overflow-wrap:normal] break-normal'}>{ex.code}</pre>}
          {ex.output && (
            <pre className="mt-1 overflow-x-auto rounded-lg bg-[#f7f9fa] px-3 py-2 text-[12.5px] leading-[19px] text-[#3a3a3a] [overflow-wrap:normal] break-normal">
              <span className="mb-1 block font-sans text-[11px] font-bold text-[#777]">출력</span>
              {ex.output}
            </pre>
          )}
        </div>
      )}
    </div>
  )
}

const RES_KIND: Record<RoleResource['kind'], { label: string; tone: string }> = {
  book: { label: '책', tone: 'bg-[#efe9ff] text-[#5b3fc4]' },
  course: { label: '강의', tone: 'bg-[#e6f6ec] text-[#16794a]' },
  doc: { label: '문서', tone: 'bg-[#eef1f4] text-[#4a5563]' },
  video: { label: '영상', tone: 'bg-[#fdeceb] text-[#b42318]' },
  internal: { label: '우리 자료', tone: 'bg-[#e7edff] text-[#3657c8]' },
}

function ResourceCard({ x, compact = false }: { x: RoleResource; compact?: boolean }) {
  const k = RES_KIND[x.kind]
  return (
    <a
      href={x.url}
      target="_blank"
      rel="noopener noreferrer"
      className={'group block rounded-lg border border-[#e2e8ec] bg-white hover:border-[#9db3ea] ' + (compact ? 'px-3 py-2' : 'px-4 py-3')}
    >
      <div className="flex flex-wrap items-center gap-x-1.5 gap-y-1">
        <span className={'rounded px-1.5 text-[11px] font-bold leading-[18px] ' + k.tone}>{k.label}</span>
        <span className={'font-semibold text-[#272727] group-hover:underline ' + (compact ? 'text-[14px]' : 'text-[15px]')}>{plainRole(x.title)}</span>
        <span className="text-[11.5px] text-[#999]">
          {x.lang === 'ko' ? '한국어' : '영어'} · {x.level}
          {x.free && ' · 무료'}
        </span>
      </div>
      {x.by && <div className="mt-0.5 text-[12px] text-[#999]">{x.by}</div>}
      <div className={'mt-1 text-[#555] ' + (compact ? 'text-[13px] leading-[19px]' : 'text-[14px] leading-[21px]')}>{plainRole(x.why)}</div>
    </a>
  )
}

/** 공고 본문 아래 — 이 자리 준비 로드맵(단계 · 목표 · 해 볼 과제 · 자료). */
export function RoleStudyPath({ r }: { r: RoleReading }) {
  const steps = r.study_path || []
  const res = r.resources || []
  if (!steps.length) return null
  return (
    <section className="break-keep [overflow-wrap:anywhere]">
      <h3 className="flex flex-wrap items-baseline gap-x-2 pb-3 mb-4 border-b-2 border-[#272727] text-xl font-bold leading-[29px] text-[#272727]">
        이 자리 준비 로드맵
        <span className="text-[13px] font-normal text-[#777]">위 자격요건을 공부 순서로 — 단계마다 목표 · 해 볼 과제 · 자료</span>
      </h3>
      <ol>
        {steps.map((st, i) => {
          const items = st.resources.map((id) => res.find((x) => x.id === id)).filter((x): x is RoleResource => !!x)
          return (
            <li key={i} className="relative pl-12 pb-8 last:pb-0">
              <span className="absolute left-0 top-0 grid h-8 w-8 place-items-center rounded-full bg-[#3657c8] text-[14px] font-bold text-white">{i + 1}</span>
              {i < steps.length - 1 && <span aria-hidden className="absolute left-[15.5px] top-9 bottom-1 w-px bg-[#d9e2f5]" />}
              <div className="flex flex-wrap items-baseline gap-x-2">
                <span className="text-[17px] font-bold text-[#272727]">{st.title}</span>
                {st.time && <span className="text-[13px] text-[#777]">{st.time}</span>}
              </div>
              <p className="mt-1 text-[15px] leading-[24px] text-[#3a3a3a]">
                <b className="font-semibold text-[#272727]">목표</b> · <RichText text={st.goal} sources={r.sources} />
              </p>
              <div className="mt-2 rounded-lg bg-[#f5f8ff] px-3.5 py-2.5 text-[14.5px] leading-[23px] text-[#3a3a3a]">
                <b className="font-semibold text-[#3657c8]">해 볼 과제</b> · <RichText text={st.task} sources={r.sources} />
              </div>
              {items.length > 0 && (
                <div className="mt-3 grid gap-2 sm:grid-cols-2">
                  {items.map((x) => (
                    <ResourceCard key={x.id} x={x} compact />
                  ))}
                </div>
              )}
            </li>
          )
        })}
      </ol>
      <p className="mt-4 text-[12.5px] text-[#999]">책·강의는 조사 때 실제로 있는지 확인한 것만 실었습니다. 가격·최신판은 링크에서 확인하세요.</p>
    </section>
  )
}

function H3({ title, sub }: { title: string; sub?: string }) {
  return (
    <h3 className="flex flex-wrap items-baseline gap-x-2 pb-3 mb-4 border-b-2 border-[#272727] text-xl font-bold leading-[29px] text-[#272727]">
      {title}
      {sub && <span className="text-[13px] font-normal text-[#777]">{sub}</span>}
    </h3>
  )
}

/** 연봉 막대 — 0 부터 같은 눈금. 이 회사는 파랑, 비교 회사는 회색. 금액은 막대 끝 바깥 글자로(색은 글자에 안 쓴다),
 *  기준·출처는 막대 밑에 늘 보인다. 막대에 올리면 같은 내용이 툴팁으로 — 금액(amount)이 없는 줄은 글로만 그린다. */
function PayChart({ rows, company, sources }: { rows: RolePay['rows']; company: string; sources: RoleSource[] }) {
  const [hover, setHover] = useState<number | null>(null)
  const max = Math.max(...rows.map((x) => x.amount || 0))
  const hasPeer = rows.some((x) => x.peer)
  return (
    <div className="rounded-lg border border-[#e4e4e4] px-4 pt-4 pb-2 break-keep [overflow-wrap:anywhere]">
      {hasPeer && (
        <div className="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-[12.5px] text-[#555]">
          <span className="inline-flex items-center gap-1.5">
            <i className="inline-block h-2.5 w-2.5 rounded-sm bg-[#3657c8]" />
            {company}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <i className="inline-block h-2.5 w-2.5 rounded-sm bg-[#b8bdc8]" />
            다른 회사(비교)
          </span>
        </div>
      )}
      <ul role="list" aria-label="연봉 막대 그래프">
        {rows.map((row, i) => {
          const w = max && row.amount ? Math.max(2, (row.amount / max) * 100) : 0
          return (
            <li
              key={i}
              className={'grid grid-cols-1 gap-1 rounded-md px-1 py-2.5 sm:grid-cols-[112px_minmax(0,1fr)] sm:gap-3 [&>*]:min-w-0 ' + (hover === i ? 'bg-[#f6f8fc]' : '')}
              onMouseEnter={() => setHover(i)}
              onMouseLeave={() => setHover(null)}
            >
              <div className={'pt-0.5 text-[13.5px] font-semibold ' + (row.peer ? 'text-[#888]' : 'text-[#444]')}>{row.label}</div>
              <div>
                {row.amount ? (
                  <div className="flex items-center gap-2" title={`${row.label} ${row.value} · ${row.basis}`} aria-label={`${row.label} ${row.value}, ${row.basis}`}>
                    <div className="relative h-5 min-w-0 flex-1">
                      <div
                        className={'h-full rounded-r-[4px] transition-[filter] ' + (row.peer ? 'bg-[#b8bdc8]' : 'bg-[#3657c8]') + (hover === i ? ' brightness-110' : '')}
                        style={{ width: `${w}%` }}
                      />
                    </div>
                    <span className={'w-[112px] shrink-0 text-[15px] font-bold tabular-nums ' + (row.peer ? 'text-[#666]' : 'text-[#272727]')}>{row.value}</span>
                  </div>
                ) : (
                  <span className="text-[15px] font-bold text-[#272727]">{row.value}</span>
                )}
                <div className="mt-1 flex flex-wrap items-baseline gap-x-2 text-[12.5px] leading-[19px] text-[#777]">
                  <span className="rounded-full bg-[#eef2fb] px-2 text-[11px] font-semibold leading-[18px] text-[#3657c8]">{row.basis}</span>
                  {row.note && (
                    <span>
                      <RichText text={row.note} sources={sources} />
                    </span>
                  )}
                </div>
              </div>
            </li>
          )
        })}
      </ul>
      <div className="mt-1 border-t border-[#efefef] pt-1.5 text-right text-[11.5px] text-[#999]">막대는 0원부터 같은 눈금 · 단위 만원</div>
    </div>
  )
}

/** 공고 원문 위 — 초봉·평균 연봉(숫자마다 기준과 출처) · 복지. */
export function RolePayBenefits({ r }: { r: RoleReading }) {
  const { pay, benefits, sources } = r
  if (!pay && !benefits) return null
  return (
    <>
      {pay && (
        <section>
          <H3 title="연봉" sub="숫자마다 기준이 다릅니다 — 기준 칸을 같이 보세요" />
          <p className="mb-4 text-[15.5px] leading-[25px] text-[#272727]">
            <RichText text={pay.summary} sources={sources} />
          </p>
          <PayChart rows={pay.rows} company={r.company} sources={sources} />
          {pay.how && (
            <p className="mt-3 rounded-lg bg-[#f5f8ff] px-3.5 py-2.5 text-[14px] leading-[23px] text-[#3a3a3a]">
              <b className="font-semibold text-[#3657c8]">읽는 법</b> · <RichText text={pay.how} sources={sources} />
            </p>
          )}
        </section>
      )}
      {benefits && benefits.items.length > 0 && (
        <section>
          <H3 title="복지" sub="회사가 공식으로 밝힌 것" />
          <ul className="grid gap-x-6 gap-y-2.5 sm:grid-cols-2">
            {benefits.items.map((b, i) => (
              <li key={i} className="flex gap-2 text-[14.5px] leading-[22px]">
                <span className="shrink-0 font-semibold text-[#272727]">{b.name}</span>
                <span className="text-[#555]">
                  <RichText text={b.detail} sources={sources} />
                </span>
              </li>
            ))}
          </ul>
          {benefits.note && (
            <p className="mt-3 text-[13px] leading-[21px] text-[#888]">
              <RichText text={benefits.note} sources={sources} />
            </p>
          )}
        </section>
      )}
    </>
  )
}

/** 맨 밑 — 회사 위치. */
export function RoleLocation({ r }: { r: RoleReading }) {
  const loc = r.location
  if (!loc) return null
  return (
    <section>
      <H3 title="회사 위치" />
      <div className="flex flex-col gap-3 rounded-lg border border-[#e4e4e4] px-4 py-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <div className="text-[15px] font-bold text-[#272727]">{loc.name}</div>
          <div className="mt-0.5 text-[15px] leading-[23px] text-[#3a3a3a]">
            {loc.postal && <span className="mr-1 text-[#999]">({loc.postal})</span>}
            {loc.address}
          </div>
          {loc.near && (
            <div className="mt-1 text-[13.5px] text-[#666]">
              <RichText text={loc.near} sources={r.sources} />
            </div>
          )}
        </div>
        {loc.map_url && (
          <a href={loc.map_url} target="_blank" rel="noopener noreferrer" className="shrink-0 rounded-lg bg-[#3657c8] px-4 py-2 text-center text-[14px] font-semibold text-white no-underline hover:bg-[#2c49ab]">
            지도에서 보기
          </a>
        )}
      </div>
      {loc.note && (
        <p className="mt-2 text-[13px] leading-[21px] text-[#888]">
          <RichText text={loc.note} sources={r.sources} />
        </p>
      )}
    </section>
  )
}

/** 오른쪽 칸 — 맞는 사람 · 면접 질문 · 출처. */
export function RoleAside({ r }: { r: RoleReading }) {
  const [allSrc, setAllSrc] = useState(false)
  const shown = allSrc ? r.sources : r.sources.slice(0, 5)
  return (
    <div className="rounded-[22px] border border-[#e2e8ec] bg-white px-6 py-6 break-keep [overflow-wrap:anywhere]">
      <div className="text-[17px] font-bold text-[#272727]">이 자리 더 알아보기</div>
      <div className="mt-0.5 text-[13px] text-[#777]">
        {r.company} · {r.role}
        {r.team && (
          <>
            {' · '}
            <RichText text={r.team} sources={r.sources} />
          </>
        )}
      </div>

      {r.fit && (
        <div className="mt-5 space-y-4">
          <AsideList title="잘 맞는 사람" tone="text-[#067a06]" items={r.fit.good} sources={r.sources} />
          <AsideList title="힘들 수 있는 점" tone="text-[#b42323]" items={r.fit.hard} sources={r.sources} />
        </div>
      )}

      {r.interview && r.interview.length > 0 && (
        <div className="mt-6">
          <div className="text-[14px] font-bold text-[#272727]">면접에서 나올 만한 질문</div>
          <div className="mb-2 text-[12px] text-[#999]">회사 발표에 나온 실제 문제로 만든 예상 질문</div>
          <ul className="space-y-2">
            {r.interview.map((q, i) => (
              <li key={i} className="rounded-lg bg-[#f7f9fa] px-3 py-2 text-[14px] leading-[21px]">
                <div className="font-medium text-[#272727]">
                  <RichText text={q.q} sources={r.sources} />
                </div>
                <div className="mt-0.5 text-[12.5px] text-[#777]">
                  <RichText text={q.a} sources={r.sources} />
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="mt-6">
        <div className="text-[14px] font-bold text-[#272727]">출처</div>
        <ol className="mt-2 space-y-2">
          {shown.map((s) => (
            <li key={s.n} className="grid grid-cols-[18px_1fr] gap-1 text-[13px] leading-[19px]">
              <span className="tabular-nums text-[#999]">{s.n}</span>
              <span className="min-w-0">
                <a href={s.url} target="_blank" rel="noopener noreferrer" className="text-[#272727] hover:underline">
                  {plainRole(s.title) || s.title}
                </a>
                <span className="block text-[11.5px] text-[#999]">
                  {SRC_KIND[s.kind]}
                  {s.date && ` · ${s.date}`}
                  {s.note && ` · ${s.note}`}
                </span>
              </span>
            </li>
          ))}
        </ol>
        {r.sources.length > 5 && (
          <button type="button" onClick={() => setAllSrc((v) => !v)} className="mt-2 text-[13px] font-medium text-[#3657c8] hover:underline">
            {allSrc ? '출처 줄이기' : `출처 ${r.sources.length}개 모두 보기`}
          </button>
        )}
        {r.caveat && (
          <p className="mt-3 text-[12px] leading-[18px] text-[#777]">
            <RichText text={r.caveat} sources={r.sources} />
          </p>
        )}
      </div>
    </div>
  )
}

function AsideList({ title, tone, items, sources }: { title: string; tone: string; items: string[]; sources: RoleSource[] }) {
  return (
    <div>
      <div className={'text-[14px] font-bold ' + tone}>{title}</div>
      <ul className="mt-1 space-y-1 text-[14px] leading-[21px] text-[#474747]">
        {items.map((it, i) => (
          <li key={i} className="flex gap-1.5">
            <span aria-hidden className="text-[#bbb]">
              ·
            </span>
            <span>
              <RichText text={it} sources={sources} />
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}
