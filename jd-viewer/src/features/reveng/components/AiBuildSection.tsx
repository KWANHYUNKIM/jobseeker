// 'AI 는 어떻게 만들었나' — 어떤 에이전트인지, LLM 을 직접 만들었는지 빌려 쓰는지,
// 그렇게 만들면 고객에게 얼마를 받고 원가는 어디서 들어 무엇이 남는지.
//
// 이 탭을 읽는 사람은 그대로 만들어 보려고 온다. 모델을 '자체 학습'이라고만 적으면
// 자기가 따라 할 수 있는지 알 수 없어서, 모델마다 직접 만든 것 / 남의 모델을 다듬은 것 /
// 빌려 쓴 것 / 비공개를 kind 로 갈라 세어 보인다. 데이터는 companies/<slug>.json 의 ai_build.
import type { AiBuild, AiModel, AiMoneyItem, Company } from '../hooks/useReveng'
import { Md } from '../../../components/Md'
import { BigHead, ConfTag } from './RevengBits'

const KIND: { key: AiModel['kind']; label: string }[] = [
  { key: 'own', label: '직접 만든 것' },
  { key: 'tuned', label: '남의 모델을 다듬은 것' },
  { key: 'external', label: '남의 모델을 빌려 쓴 것' },
  { key: 'unknown', label: '공개 안 됨' },
]

const conf = (c?: string) => <ConfTag c={c} label={c === 'unknown' ? '미공개' : undefined} />

function Num({ n }: { n: number }) {
  return <span className="grid place-items-center w-[22px] h-[22px] shrink-0 rounded-full bg-[#272727] text-xs font-bold text-white">{n}</span>
}

function Steps({ items }: { items: string[] }) {
  return (
    <ol className="mt-[14px] flex flex-col gap-3">
      {items.map((x, i) => (
        <li key={x} className="flex gap-3 text-[15px] leading-6 text-[#474747]">
          <Num n={i + 1} />
          <span className="min-w-0">
            <Md>{x}</Md>
          </span>
        </li>
      ))}
    </ol>
  )
}

function ModelTable({ models }: { models: AiModel[] }) {
  const cols = 'md:grid md:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)_minmax(0,1.3fr)_minmax(0,0.8fr)_96px] md:gap-4'
  const lab = (t: string) => <span className="md:hidden block mt-2 text-xs text-[#777]">{t}</span>
  return (
    <div className="min-w-0 rounded-[20px] border border-[#e2e8ec] overflow-hidden">
      <div className={'hidden bg-[#f9fafb] border-b border-[#e2e8ec] px-4 py-3 text-[13px] text-[#777] ' + cols}>
        <span>모델</span>
        <span>맡은 일</span>
        <span>직접 만들었나</span>
        <span>누구 것</span>
        <span>근거</span>
      </div>
      {models.map((m) => (
        <div key={m.name} className={'px-4 py-[14px] border-b last:border-b-0 border-[#e2e8ec] text-[15px] leading-[23px] text-[#474747] ' + cols}>
          <b className="block text-[16px] md:text-[15px] text-[#272727]">{m.name}</b>
          <div>
            {lab('맡은 일')}
            {m.role}
          </div>
          <div>
            {lab('직접 만들었나')}
            <span className={'inline-block rounded px-2 text-[13px] leading-[22px] ' + (m.kind === 'own' ? 'bg-[#fff0f0] text-(--color-accent)' : 'bg-[#f1f4f8] text-[#474747]')}>
              {m.origin}
            </span>
          </div>
          <div>
            {lab('누구 것')}
            {m.provider}
          </div>
          <div>
            {lab('근거')}
            {conf(m.confidence)}
            {m.sources?.[0] && (
              <a href={m.sources[0].url} target="_blank" rel="noreferrer noopener" title={m.sources[0].title} className="block mt-1 text-[13px] text-[#777] underline">
                {m.sources[0].publisher || new URL(m.sources[0].url).hostname}
              </a>
            )}
          </div>
        </div>
      ))}
    </div>
  )
}

function MoneyBox({ title, items, text }: { title: string; items?: AiMoneyItem[]; text?: string }) {
  return (
    <div className="min-w-0 rounded-[16px] border border-[#e2e8ec] bg-white p-[18px]">
      <div className="text-sm font-bold text-(--color-accent)">{title}</div>
      {items && (
        <ul className="mt-[10px] flex flex-col gap-[10px]">
          {items.map((x) => (
            <li key={x.text} className="text-[15px] leading-6 text-[#474747]">
              <Md>{x.text}</Md>
              <span className="ml-[6px] align-[1px]">{conf(x.confidence)}</span>
            </li>
          ))}
        </ul>
      )}
      {text && (
        <p className="mt-[10px] text-[15px] leading-[25px] text-[#474747]">
          <Md>{text}</Md>
        </p>
      )}
    </div>
  )
}

function Arrow() {
  return (
    <span aria-hidden className="grid place-items-center h-7 md:h-auto text-lg text-[#bbb] rotate-90 md:rotate-0">
      →
    </span>
  )
}

function Process({ p }: { p: NonNullable<AiBuild['process']> }) {
  return (
    <div className="mt-[26px] rounded-[20px] border border-[#e2e8ec] px-4 py-5 md:p-6">
      <h3 className="flex flex-wrap items-center gap-2 text-[17px] md:text-[19px] font-bold tracking-[-0.3px] text-[#272727]">
        어떻게 일하나 — 주로 쓰는 작업 프로세스
        {p.kind && <span className="rounded bg-[#f1f4f8] px-2 text-[13px] leading-[22px] font-normal text-[#474747]">{p.kind}</span>}
      </h3>
      <p className="mt-[10px] text-[15px] leading-[25px] md:text-[16px] md:leading-[27px] text-[#474747]">
        <Md>{p.summary}</Md>
      </p>
      <ol className="mt-[18px] grid md:grid-flow-col md:auto-cols-[minmax(200px,1fr)] md:overflow-x-auto md:pb-2">
        {p.steps.map((s, i) => (
          <li key={s.name} className="flex flex-col md:flex-row min-w-0">
            <div className="flex-1 min-w-0 rounded-[16px] bg-[#f7f9fa] p-4 break-keep">
              <div className="flex items-start gap-2">
                <Num n={i + 1} />
                <b className="min-w-0 flex-1 text-[15px] leading-[22px] text-[#272727]">{s.name}</b>
                <span className="shrink-0">{conf(s.confidence)}</span>
              </div>
              <p className="mt-2 text-[14px] leading-[22px] text-[#474747]">
                <Md>{s.what}</Md>
              </p>
              {s.gate && (
                <div className="mt-[10px] inline-block rounded-[6px] border border-(--color-accent) px-2 py-[2px] text-[12px] leading-[18px] text-(--color-accent)">
                  관문 · {s.gate}
                </div>
              )}
              {s.sources?.[0] && (
                <a href={s.sources[0].url} target="_blank" rel="noreferrer noopener" title={s.sources[0].title} className="block mt-2 text-[12px] text-[#777] underline">
                  {s.sources[0].publisher || new URL(s.sources[0].url).hostname}
                </a>
              )}
            </div>
            {i < p.steps.length - 1 && (
              <span aria-hidden className="grid place-items-center h-7 md:h-auto md:w-6 shrink-0 text-lg text-[#bbb] rotate-90 md:rotate-0">
                →
              </span>
            )}
          </li>
        ))}
      </ol>
      {(p.people || p.cadence) && (
        <p className="mt-4 text-[14px] leading-[22px] text-[#555]">
          <b className="text-[#272727]">사람과 AI 의 몫</b>
          {p.people && <> · {p.people}</>}
          {p.cadence && <> · {p.cadence}</>}
        </p>
      )}
    </div>
  )
}

function Money({ money }: { money: NonNullable<AiBuild['money']> }) {
  return (
    <div className="mt-[26px] rounded-[20px] bg-[#f7f9fa] px-4 py-[22px] md:px-6 md:py-[26px]">
      <h3 className="text-[19px] font-bold tracking-[-0.3px] text-[#272727]">이렇게 만들면 돈은 이렇게 남는다</h3>
      <p className="mt-[6px] text-sm text-[#555]">과금 단위 · {money.unit}</p>
      <div className="mt-[18px] grid md:grid-cols-[minmax(0,1fr)_28px_minmax(0,1fr)_28px_minmax(0,1fr)]">
        <MoneyBox title="고객이 내는 값" items={money.price} />
        <Arrow />
        <MoneyBox title="원가가 드는 곳" items={money.cost} />
        <Arrow />
        <MoneyBox title="남는 구조" text={money.margin} />
      </div>
      {money.calc && money.calc.length > 0 && (
        <div className="mt-[14px] flex flex-col gap-2">
          {money.calc.map((x) => (
            <div key={x.text} className="rounded-[12px] border border-dashed border-[#e2e8ec] bg-white px-[14px] py-[10px] text-[15px] leading-6 text-[#272727]">
              <b className="mr-[6px] text-(--color-accent)">계산</b>
              <Md>{x.text}</Md>
              <span className="ml-[6px] align-[1px]">{conf(x.confidence)}</span>
            </div>
          ))}
        </div>
      )}
      {money.build && money.build.length > 0 && (
        <div className="mt-[14px] rounded-[20px] border border-[#e2e8ec] bg-white px-4 py-5 md:p-6">
          <h4 className="text-[17px] font-bold text-[#272727]">직접 만든다면 가격은</h4>
          <Steps items={money.build} />
        </div>
      )}
    </div>
  )
}

export function AiBuildSection({ c }: { c: Company }) {
  const a = c.ai_build
  if (!a) return null
  const counts = KIND.map((k) => ({ ...k, n: a.models.filter((m) => m.kind === k.key).length })).filter((k) => k.n > 0)
  return (
    <section id="ai" className="scroll-mt-28">
      <BigHead title="AI 는 어떻게 만들었나" sub="어떤 에이전트인지, LLM 을 직접 만들었는지 빌려 쓰는지" />
      <p className="mt-[22px] max-w-[980px] text-[17px] leading-[27px] md:text-[19px] md:leading-[31px] font-bold tracking-[-0.3px] text-[#272727]">
        <Md>{a.summary}</Md>
      </p>
      <div className="mt-[14px] flex flex-wrap gap-2 text-sm text-[#474747]">
        {counts.map((k) => (
          <span key={k.key} className={'rounded-full border bg-white px-3 py-1 ' + (k.key === 'own' ? 'border-(--color-accent) text-(--color-accent)' : 'border-[#e2e8ec]')}>
            {k.label}
            <b className={'ml-1 ' + (k.key === 'own' ? 'text-(--color-accent)' : 'text-[#272727]')}>{k.n}</b>
          </span>
        ))}
      </div>
      <div className="mt-[26px] grid gap-5 lg:grid-cols-[360px_minmax(0,1fr)] items-start">
        <div className="rounded-[20px] bg-[#f7f9fa] p-6">
          <div className="flex items-center gap-2 text-[15px] font-bold text-[#555]">
            어떤 에이전트인가 {conf(a.agent.confidence)}
          </div>
          <div className="mt-2 text-[17px] leading-[27px] font-bold text-[#272727]">
            <Md>{a.agent.type}</Md>
          </div>
          <dl className="mt-[18px] flex flex-col gap-[14px]">
            <div>
              <dt className="text-[13px] text-[#777]">도는 방식</dt>
              <dd className="mt-1 text-[15px] leading-6 text-[#474747]">
                <Md>{a.agent.loop}</Md>
              </dd>
            </div>
            <div>
              <dt className="text-[13px] text-[#777]">하네스(에이전트 뼈대)</dt>
              <dd className="mt-1 text-[15px] leading-6 text-[#474747]">
                <Md>{a.agent.harness}</Md>
              </dd>
            </div>
          </dl>
        </div>
        <ModelTable models={a.models} />
      </div>
      {a.process && a.process.steps.length > 0 && <Process p={a.process} />}
      {a.dev && a.dev.length > 0 && (
        <div className="mt-[26px] rounded-[20px] border border-[#e2e8ec] px-4 py-5 md:p-6">
          <h3 className="text-[17px] font-bold text-[#272727]">이걸 보고 직접 만든다면</h3>
          <Steps items={a.dev} />
        </div>
      )}
      {a.money && <Money money={a.money} />}
    </section>
  )
}
