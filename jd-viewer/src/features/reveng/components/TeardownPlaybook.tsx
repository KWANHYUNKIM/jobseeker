// 회사 개요의 '구축 설명서' 부분 — 대표 기술, 해결→수익, 문제 하나, 사이드 프로젝트 요약.
//
// 이 탭을 읽는 사람은 한국에 없는 것을 직접 만들려고 온다. 그래서 문제 하나를
// '무엇을 했나'가 아니라 '어떻게 구축했고, 막힌 곳을 무슨 기술로 뚫었고, 그걸 풀어서
// 어떤 돈이 됐나' 순서로 보여 준다. 구축 순서 · 막힌 곳 · 접목 기술은 엔진이 이미 쓰는
// implementation.flow · decisions · stack 에서 그대로 그린다 — 따로 적게 하면 같은 내용이
// 두 벌이 되고 곧 서로 어긋난다. 엔진이 새로 채우는 것은 signature · money_chain ·
// shots · rebuild 넷뿐이고, 없으면 그 상자만 빠진다.
import type { Company, Decision, Domain, Feature, MoneyLink, Rebuild } from '../hooks/useReveng'
import { onLinkClick } from '../../../utils/navigation'
import { paths } from '../../../utils/urls'
import { Md, MdBlock } from '../../../components/Md'
import { BigHead, ConfTag } from './RevengBits'

const head = (name: string) => name.split(' — ')[0]
// '접목한 기술' 알약에는 이름만 남긴다 — 도메인 tech 는 'OpenAPI 3.0 스키마 주도 BFF(oapi-codegen · …), …' 처럼 문장이다
const techName = (t: string) => {
  const s = t.split(/[(,，→]| — | \/ /)[0].trim()
  return s.length > 28 ? s.slice(0, 27) + '…' : s
}
const goTo = (id: string) => document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
const domIndex = (c: Company, name?: string) => (c.domains ?? []).findIndex((d) => d.name === name)

function No({ n, lg }: { n: number | string; lg?: boolean }) {
  return (
    <span
      className={
        'grid place-items-center shrink-0 rounded-full bg-[#272727] font-bold text-white ' +
        (lg ? 'w-8 h-8 text-sm' : 'w-[22px] h-[22px] text-xs')
      }
    >
      {n}
    </span>
  )
}

function Label({ children }: { children: React.ReactNode }) {
  return <div className="text-sm font-bold text-(--color-accent)">{children}</div>
}

// ── 대표 기술 ────────────────────────────────────────────────
export function SignatureSection({ c }: { c: Company }) {
  const s = c.signature
  if (!s) return null
  const di = domIndex(c, s.domain)
  return (
    <section id="sig" className="scroll-mt-28">
      <BigHead title="대표 기술" sub="이 회사에 오면 꼭 봐야 할 것, 그리고 거기에 얹은 기술들" />
      <div className="mt-[22px] grid gap-6 rounded-[24px] md:rounded-[30px] bg-[#272727] p-5 md:p-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)] lg:gap-8">
        <div className="reveng-dark min-w-0">
          <div className="text-sm font-bold text-[#ff9a9a]">대표 기술</div>
          <h3 className="mt-[6px] text-[22px] leading-[31px] md:text-[28px] md:leading-[38px] font-bold tracking-[-0.5px] text-white">
            <Md>{s.name}</Md>
          </h3>
          <MdBlock className="mt-[10px] text-[15px] leading-[25px] md:text-base md:leading-[27px] text-[#ddd]">{s.what}</MdBlock>
          {s.proof && s.proof.length > 0 && (
            <ul className="mt-[18px] flex flex-col gap-2">
              {s.proof.map((p) => (
                <li key={p.text} className="rounded-[14px] bg-white/[0.08] px-[14px] py-[10px] text-sm leading-[22px] text-[#ddd]">
                  <Md>{p.text}</Md>
                  <span className="ml-[6px] align-[1px]">
                    <ConfTag c={p.confidence} label={p.confidence === 'unknown' ? '미공개' : undefined} />
                  </span>
                </li>
              ))}
            </ul>
          )}
          {di >= 0 && (
            <button type="button" onClick={() => goTo(`dom-${di + 1}`)} className="mt-4 text-sm text-[#ff9a9a] hover:underline">
              만든 방법 보기 ›
            </button>
          )}
        </div>
        {s.recipe && s.recipe.length > 0 && (
          <div className="min-w-0 rounded-[22px] bg-white px-4 py-[18px] md:px-6 md:py-[22px]">
            <h4 className="text-base font-bold text-[#272727]">이 대표 기술에 얹은 기술</h4>
            <p className="mt-[2px] text-[13px] text-[#777]">대표 기술 하나를 내리려고 함께 쓴 것들</p>
            <ol className="mt-4 flex flex-col gap-2">
              {s.recipe.map((r) => {
                const ri = domIndex(c, r.domain)
                const body = (
                  <>
                    <span className="grid place-items-center w-[22px] h-[22px] shrink-0 rounded-full bg-(--color-accent) text-sm font-bold text-white">+</span>
                    <div className="min-w-0">
                      <b className="block text-[15px] text-[#272727]">
                        <Md>{r.name}</Md>
                      </b>
                      {r.detail && (
                        <span className="block text-[13px] leading-[21px] text-[#555]">
                          <Md>{r.detail}</Md>
                        </span>
                      )}
                    </div>
                  </>
                )
                return (
                  <li key={r.name}>
                    {ri >= 0 ? (
                      <button type="button" onClick={() => goTo(`dom-${ri + 1}`)} className="w-full flex gap-3 items-start text-left rounded-[14px] bg-[#f7f9fa] px-[14px] py-3 hover:bg-hover-bg">
                        {body}
                      </button>
                    ) : (
                      <div className="flex gap-3 items-start rounded-[14px] bg-[#f7f9fa] px-[14px] py-3">{body}</div>
                    )}
                  </li>
                )
              })}
            </ol>
            {s.point && (
              <p className="mt-3 text-sm leading-[22px] text-[#474747]">
                = <Md>{s.point}</Md>
              </p>
            )}
          </div>
        )}
      </div>
    </section>
  )
}

// ── 무엇을 해결해서 돈이 됐나 ─────────────────────────────────
const CHAIN_COLS = 'md:grid-cols-[32px_minmax(0,1fr)_24px_minmax(0,1fr)_24px_minmax(0,1fr)_minmax(0,0.9fr)]'

function Arrow() {
  return <span className="text-center text-[#bbb] rotate-90 md:rotate-0 h-[14px] md:h-auto leading-none">→</span>
}

export function MoneyChain({ c }: { c: Company }) {
  const rows = c.money_chain ?? []
  if (!rows.length) return null
  return (
    <section id="money" className="scroll-mt-28">
      <BigHead title="무엇을 해결해서 돈이 됐나" sub="문제 → 해결 → 바뀐 것 → 돈줄" />
      <div className={'mt-[22px] hidden md:grid gap-3 px-5 text-xs text-[#777] ' + CHAIN_COLS}>
        <span />
        <span>풀기 전 문제</span>
        <span />
        <span>해결</span>
        <span />
        <span>바뀐 것</span>
        <span>돈줄</span>
      </div>
      <div className="mt-[14px] md:mt-[10px] flex flex-col gap-[10px]">
        {rows.map((m) => {
          const di = domIndex(c, m.domain)
          return (
            <button
              key={m.domain}
              type="button"
              onClick={() => di >= 0 && goTo(`dom-${di + 1}`)}
              className={'grid grid-cols-1 gap-[6px] md:gap-3 items-center text-left rounded-[20px] border border-[#e2e8ec] bg-white px-[18px] md:px-5 py-4 hover:border-hover-line ' + CHAIN_COLS}
            >
              <No n={di + 1} />
              <Cell t="문제" v={m.problem} />
              <Arrow />
              <Cell t="해결" v={m.solution} />
              <Arrow />
              <Cell t="바뀐 것" v={m.change} />
              <Revenue m={m} />
            </button>
          )
        })}
      </div>
    </section>
  )
}

function Cell({ t, v }: { t: string; v?: string }) {
  return (
    <div className="min-w-0">
      <span className="text-xs text-[#777]">{t}</span>
      <p className="mt-[2px] text-sm leading-[22px] text-[#272727]">{v ? <Md>{v}</Md> : '—'}</p>
    </div>
  )
}

function Revenue({ m }: { m: MoneyLink }) {
  return (
    <div className="rounded-[12px] bg-(--color-accent-weak) px-3 py-[10px]">
      <span className="text-xs font-bold text-(--color-accent)">
        <Md>{m.revenue}</Md>
      </span>
      {m.stream && <p className="mt-[2px] text-sm leading-[21px] text-[#272727]">{m.stream}</p>}
      <div className="mt-[6px]">
        <ConfTag c={m.confidence} />
      </div>
    </div>
  )
}

// ── 문제 하나 ─────────────────────────────────────────────────
const MAX_FLOW = 10
const MAX_DECISIONS = 4

export function ProblemCase({ c, d, no }: { c: Company; d: Domain; no: number }) {
  const [title, ...rest] = d.name.split(' — ')
  const feats = (c.features ?? []).map((f, k) => ({ f, no: k + 1 })).filter((x) => x.f.domain === d.name)
  const link = (c.money_chain ?? []).find((m) => m.domain === d.name)
  const stream = link?.stream ?? (c.revenue_streams ?? []).find((r) => r.domains?.includes(d.name))?.name
  const stack = [...new Set(feats.flatMap((x) => (x.f.implementation?.stack ?? []).map((s) => s.tech)))]
  const mix = [...new Set((stack.length ? stack : (d.tech ?? []).map((t) => t.tech)).map(techName))].slice(0, 8)
  const flow = feats.flatMap((x) => x.f.implementation?.flow ?? [])
  const decisions = feats.flatMap((x) => (x.f.implementation?.decisions ?? []).map((dc) => ({ dc, f: x.f })))
  const firstFeat = feats[0]?.f

  return (
    <article id={`dom-${no}`} className="scroll-mt-28 rounded-[20px] md:rounded-[24px] border border-[#e2e8ec] bg-white px-[18px] md:px-7 pt-5 md:pt-6 pb-[22px]">
      <div className="flex items-start gap-[14px]">
        <span className="mt-[2px]">
          <No n={no} lg />
        </span>
        <div className="min-w-0 flex-1">
          <h3 className="text-[18px] leading-[27px] md:text-[20px] md:leading-[29px] font-bold text-[#272727]">{title}</h3>
          {rest.length > 0 && <p className="mt-[2px] text-sm md:text-[15px] text-[#555]">{rest.join(' — ')}</p>}
        </div>
        <div className="hidden md:flex shrink-0 flex-wrap justify-end gap-1">
          {stream && <span className="rounded bg-[#f67979] px-[7px] text-[13px] leading-[22px] text-white">{stream}</span>}
          {feats.map((x) => {
            const to = paths.revengFeature(c.slug, x.f.key)
            return (
              <a key={x.f.key} href={to} onClick={onLinkClick(to)} className="rounded border border-[#e2e8ec] px-[7px] text-[13px] leading-[22px] text-[#272727] hover:border-hover-line">
                기능 {x.no} ›
              </a>
            )
          })}
        </div>
      </div>

      {link && (
        <div className="mt-[18px] grid grid-cols-1 md:grid-cols-[minmax(0,1fr)_20px_minmax(0,1fr)_20px_minmax(0,1fr)] gap-[10px]">
          <StripBox t="문제" v={link.problem} />
          <Arrow />
          <StripBox t="해결" v={link.solution} />
          <Arrow />
          <div className="rounded-[16px] bg-(--color-accent-weak) px-4 py-3 text-sm leading-[22px]">
            <span className="block text-xs font-bold text-(--color-accent)">수익</span>
            <Md>{link.revenue}</Md>
            <span className="ml-[6px] align-[1px]">
              <ConfTag c={link.confidence} />
            </span>
          </div>
        </div>
      )}

      {mix.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-[6px] text-[13px] text-[#777]">
          <b className="mr-1 text-[#272727]">접목한 기술</b>
          {mix.map((t, i) => (
            <span key={t} className="contents">
              {i > 0 && <i className="not-italic text-[#bbb]">+</i>}
              <span className={'rounded-md border bg-white px-2 leading-6 ' + (i === 0 ? 'border-(--color-accent) text-(--color-accent)' : 'border-[#e2e8ec] text-[#474747]')}>{t}</span>
            </span>
          ))}
        </div>
      )}

      <div className="mt-[22px]">
        <Label>왜 어려운가</Label>
        <MdBlock className="reveng-biz mt-[6px] text-[15px] leading-[26px] md:text-base md:leading-[28px] text-[#333] [&_span.block]:inline [&_span.block]:mt-0 [&_span.block+span.block]:ml-1">{d.why}</MdBlock>
      </div>

      {d.shots && d.shots.length > 0 && <Shots shots={d.shots} />}

      {flow.length > 0 && (
        <div className="mt-[30px]">
          <Label>어떻게 구축했나</Label>
          <ol className="mt-3 grid grid-cols-1 md:grid-cols-2 gap-x-10">
            {flow.slice(0, MAX_FLOW).map((st, i) => (
              <li key={i} className="relative min-w-0 pb-4 pl-9 text-[15px] leading-6 md:text-base md:leading-[26px]">
                <span className="absolute left-0 top-[2px]">
                  <No n={i + 1} />
                </span>
                <b className="block font-bold text-[#272727]">
                  <Md>{st.step}</Md>
                </b>
                {st.why && (
                  <span className="block text-sm leading-[23px] text-[#474747]">
                    <Md>{st.why}</Md>
                  </span>
                )}
              </li>
            ))}
          </ol>
          {flow.length > MAX_FLOW && firstFeat && <More c={c} f={firstFeat} n={flow.length - MAX_FLOW} what="단계" />}
        </div>
      )}

      {decisions.length > 0 && (
        <div className="mt-[22px]">
          <Label>막힌 곳과 뚫은 기술</Label>
          <div className="mt-3 flex flex-col gap-[10px]">
            {decisions.slice(0, MAX_DECISIONS).map(({ dc }) => (
              <DecisionRow key={dc.question} d={dc} />
            ))}
          </div>
          {decisions.length > MAX_DECISIONS && firstFeat && <More c={c} f={firstFeat} n={decisions.length - MAX_DECISIONS} what="결정" />}
        </div>
      )}

      {d.tech && d.tech.length > 0 && (
        <div className="mt-[22px]">
          <Label>쓴 기술과 한계</Label>
          <div className={'mt-3 grid gap-3 ' + (d.tech.length > 1 ? 'md:grid-cols-2' : '')}>
            {d.tech.map((t) => (
              <div key={t.tech} className="rounded-[20px] bg-[#f7f9fa] px-[18px] md:px-[22px] pt-5 pb-[18px]">
                <h4 className="text-base font-bold leading-6 text-[#272727]">
                  <Md>{t.tech}</Md>
                  <span className="ml-[10px] align-[1px]">
                    <ConfTag c={t.confidence} />
                  </span>
                </h4>
                <div className="mt-[14px] grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-3">
                  <div>
                    <div className="text-[13px] font-bold text-[#1e8a3c]">해결한 것</div>
                    <p className="mt-[6px] text-sm leading-6 text-[#474747]">
                      <Md>{t.solves}</Md>
                    </p>
                  </div>
                  <div>
                    <div className="text-[13px] font-bold text-[#d9480f]">한계</div>
                    <p className="mt-[6px] text-sm leading-6 text-[#474747]">
                      <Md>{t.limits}</Md>
                    </p>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {d.rebuild && <RebuildCard r={d.rebuild} />}

      {feats.length > 0 && (
        <div className="md:hidden mt-[18px] flex flex-wrap gap-2">
          {feats.map((x) => {
            const to = paths.revengFeature(c.slug, x.f.key)
            return (
              <a key={x.f.key} href={to} onClick={onLinkClick(to)} className="rounded-full border border-[#e2e8ec] px-3 text-[13px] leading-8 text-[#272727]">
                기능 {x.no} 상세 ›
              </a>
            )
          })}
        </div>
      )}
    </article>
  )
}

function StripBox({ t, v }: { t: string; v: string }) {
  return (
    <div className="rounded-[16px] bg-[#f7f9fa] px-4 py-3 text-sm leading-[22px] text-[#272727]">
      <span className="block text-xs font-bold text-[#777]">{t}</span>
      <Md>{v}</Md>
    </div>
  )
}

function More({ c, f, n, what }: { c: Company; f: Feature; n: number; what: string }) {
  const to = paths.revengFeature(c.slug, f.key)
  return (
    <a href={to} onClick={onLinkClick(to)} className="inline-block mt-1 text-sm text-(--color-accent) hover:underline">
      {what} {n}개 더 — 기능 상세에서 보기 ›
    </a>
  )
}

function DecisionRow({ d }: { d: Decision }) {
  const tried = (d.alternatives ?? []).filter(Boolean)
  return (
    <div className="grid grid-cols-1 md:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)_minmax(0,1.4fr)] gap-[10px] md:gap-6 rounded-[16px] md:rounded-[20px] bg-[#f7f9fa] px-[18px] md:px-[22px] py-4 md:py-[18px]">
      <div className="min-w-0">
        <div className="text-[13px] font-bold text-(--color-accent)">막힌 곳</div>
        <p className="mt-1 text-sm leading-[23px] text-[#474747]">
          <Md>{d.question}</Md>
        </p>
      </div>
      <div className="min-w-0">
        <div className="text-[13px] font-bold text-[#777]">버린 것</div>
        <p className="mt-1 text-sm leading-[23px] text-[#777]">{tried.length ? <Md>{tried.join(' · ')}</Md> : '글에 없음'}</p>
      </div>
      <div className="min-w-0">
        <div className="text-[13px] font-bold text-[#1e8a3c]">
          뚫은 기술
          <span className="ml-[6px] align-[1px]">
            <ConfTag c={d.confidence} />
          </span>
        </div>
        <p className="mt-1 text-[15px] font-bold leading-[23px] text-[#272727]">
          <Md>{d.chosen}</Md>
        </p>
        {d.tradeoff && (
          <p className="mt-1 text-sm leading-[23px] text-[#474747]">
            <span className="text-[#d9480f]">대가 </span>
            <Md>{d.tradeoff}</Md>
          </p>
        )}
      </div>
    </div>
  )
}

function Shots({ shots }: { shots: NonNullable<Domain['shots']> }) {
  return (
    <div className="mt-[30px]">
      <Label>
        실제 화면 <span className="ml-[6px] font-normal text-[#777]">회사가 공개한 자료</span>
      </Label>
      <div className="mt-3 -mx-[18px] px-[18px] md:mx-0 md:px-0 flex md:grid md:grid-cols-3 gap-[10px] md:gap-3 overflow-x-auto md:overflow-visible snap-x snap-mandatory [scrollbar-width:none]">
        {shots.map((s, i) => (
          <figure
            key={s.src}
            className={
              'm-0 flex flex-col gap-[10px] shrink-0 basis-[82%] md:basis-auto snap-start rounded-[16px] md:rounded-[20px] border border-[#e2e8ec] bg-[#f9fafb] p-[10px] md:p-[14px] ' +
              (i === 0 && shots.length > 2 ? 'md:row-span-2' : '')
            }
          >
            <a href={s.src} target="_blank" rel="noreferrer" className="block overflow-hidden rounded-[10px] border border-[#e2e8ec] bg-white">
              <img src={s.src} alt={s.caption} loading="lazy" className="block w-full h-auto" />
            </a>
            <figcaption className="text-sm leading-[22px] text-[#474747]">
              <Md>{s.caption}</Md>
              <a href={s.source.url} target="_blank" rel="noreferrer noopener" className="block text-xs text-[#999] hover:text-(--color-accent)">
                {s.source.publisher || s.source.title}
                {s.source.date ? ` · ${s.source.date}` : ''}
              </a>
            </figcaption>
          </figure>
        ))}
      </div>
    </div>
  )
}

// ── 다시 만들기 ───────────────────────────────────────────────
const KOREA: Record<string, [string, string]> = {
  none: ['한국에 없음', 'bg-(--color-accent-weak) text-(--color-accent)'],
  partial: ['비슷한 것 있음', 'bg-[#fff4e6] text-[#d9480f]'],
  exists: ['이미 있음', 'bg-[#f1f4f8] text-[#555]'],
  unknown: ['확인 안 함', 'bg-[#f1f4f8] text-[#999]'],
}

function KoreaTag({ s }: { s?: string }) {
  const [label, cls] = KOREA[s ?? 'unknown'] ?? KOREA.unknown
  return <span className={'shrink-0 rounded px-[7px] text-[13px] leading-[22px] ' + cls}>{label}</span>
}

function DiffTag({ d }: { d: Rebuild['difficulty'] }) {
  return <span className="shrink-0 rounded bg-[#272727] px-[7px] text-[13px] leading-[22px] text-white">난이도 {d}</span>
}

function RebuildCard({ r }: { r: Rebuild }) {
  return (
    <div className="mt-[22px] rounded-[20px] border border-[#e2e8ec] px-[18px] md:px-6 py-5">
      <div className="flex flex-wrap items-center gap-2">
        <h4 className="mr-1 text-base font-bold text-[#272727]">다시 만들기</h4>
        <DiffTag d={r.difficulty} />
        <KoreaTag s={r.korea?.status} />
        <ConfTag c="inferred" label="해석" />
      </div>
      {r.korea?.note && (
        <p className="mt-2 text-sm leading-[22px] text-[#555]">
          <Md>{r.korea.note}</Md>
          {r.korea.examples && r.korea.examples.length > 0 && <span className="text-[#999]"> ({r.korea.examples.join(', ')})</span>}
        </p>
      )}
      <div className="mt-4 grid grid-cols-1 md:grid-cols-2 gap-x-8 gap-y-4">
        <div>
          <div className="text-[13px] font-bold text-[#272727]">최소 버전 — 이 순서로</div>
          <ol className="mt-2 flex flex-col gap-2">
            {r.mvp.map((m, i) => (
              <li key={m} className="flex gap-[10px] text-sm leading-[22px] text-[#474747]">
                <No n={i + 1} />
                <span className="min-w-0">
                  <Md>{m}</Md>
                </span>
              </li>
            ))}
          </ol>
        </div>
        <div className="flex flex-col gap-4">
          {r.needs && r.needs.length > 0 && (
            <div>
              <div className="text-[13px] font-bold text-[#272727]">필요한 기술</div>
              <div className="mt-2 flex flex-wrap gap-[6px]">
                {r.needs.map((n) => (
                  <span key={n} className="rounded-md border border-[#e2e8ec] bg-white px-2 text-[13px] leading-6 text-[#474747]">
                    {n}
                  </span>
                ))}
              </div>
            </div>
          )}
          {r.decide && r.decide.length > 0 && (
            <div>
              <div className="text-[13px] font-bold text-[#5b4fd6]">글에 없어 직접 정할 것</div>
              <ul className="mt-2 flex flex-col gap-[6px]">
                {r.decide.map((x) => (
                  <li key={x} className="flex gap-2 text-sm leading-[22px] text-[#474747]">
                    <span className="mt-[3px] grid place-items-center w-4 h-4 shrink-0 rounded-full bg-[#f1efff] text-[11px] font-bold text-[#5b4fd6]">?</span>
                    <span className="min-w-0">
                      <Md>{x}</Md>
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

// ── 사이드 프로젝트로 만든다면 ────────────────────────────────
const KOREA_ORDER: Record<string, number> = { none: 0, partial: 1, unknown: 2, exists: 3 }
const DIFF_ORDER: Record<string, number> = { 하: 0, 중: 1, 상: 2 }

export function RebuildSummary({ c }: { c: Company }) {
  const rows = (c.domains ?? [])
    .map((d, i) => ({ d, no: i + 1, r: d.rebuild }))
    .filter((x): x is { d: Domain; no: number; r: Rebuild } => !!x.r)
    .sort((a, b) => (KOREA_ORDER[a.r.korea?.status ?? 'unknown'] - KOREA_ORDER[b.r.korea?.status ?? 'unknown']) || (DIFF_ORDER[a.r.difficulty] - DIFF_ORDER[b.r.difficulty]))
  if (!rows.length) return null
  return (
    <section id="rebuild" className="scroll-mt-28">
      <BigHead title="사이드 프로젝트로 만든다면" sub="한국에 없는 것 · 쉬운 것부터. 각 문제의 '다시 만들기'를 모았다" />
      <div className="mt-[22px] flex flex-col gap-[10px]">
        {rows.map(({ d, no, r }) => (
          <button
            key={d.name}
            type="button"
            onClick={() => goTo(`dom-${no}`)}
            className="grid grid-cols-1 md:grid-cols-[32px_minmax(0,1fr)_auto_minmax(0,1.3fr)] gap-2 md:gap-4 items-center text-left rounded-[20px] border border-[#e2e8ec] bg-white px-[18px] md:px-5 py-4 hover:border-hover-line"
          >
            <No n={no} />
            <b className="min-w-0 text-[15px] text-[#272727]">{head(d.name)}</b>
            <span className="flex gap-1">
              <DiffTag d={r.difficulty} />
              <KoreaTag s={r.korea?.status} />
            </span>
            <span className="min-w-0 text-sm leading-[22px] text-[#474747]">
              <span className="text-[#777]">첫 단계 </span>
              <Md>{r.mvp[0]}</Md>
            </span>
          </button>
        ))}
      </div>
    </section>
  )
}
