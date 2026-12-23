// 역설계 탭의 작은 공용 조각들.
// 회사 상세(CompanyTeardown) · 화면 도해(UiSketch) · 구축 설명(TeardownPlaybook)이 함께 쓴다 — 한쪽에 두고
// 다른 쪽에서 import 하면 순환 참조가 되므로 밖으로 뺐다.
import type { Confidence, Source } from '../hooks/useReveng'

const CONF_LABEL: Record<Confidence, string> = {
  confirmed: '확인',
  inferred: '추정',
  unknown: '미확인',
}

export function ConfBadge({ c }: { c?: Confidence }) {
  if (!c || c === 'confirmed') return null // '확인'은 기본값 — 뱃지로 화면을 채우지 않는다
  return (
    <span
      className={
        'ml-1.5 align-middle px-1 py-px rounded text-xs border ' +
        (c === 'inferred'
          ? 'border-amber-500/40 text-amber-500'
          : 'border-(--color-border) text-(--color-muted)')
      }
      title={c === 'inferred' ? '공개 자료에서 추론한 내용' : '공개 자료로 확인하지 못함'}
    >
      {CONF_LABEL[c]}
    </span>
  )
}

/** 큰 제목 + 작은 회색 부제 — 개요의 구역 머리 */
export function BigHead({ title, sub }: { title: string; sub?: string }) {
  return (
    <div className="flex flex-wrap items-baseline gap-x-4">
      <h2 className="text-[22px] leading-[32px] md:text-[26px] font-bold md:leading-[37px] tracking-[-0.5px] text-[#272727]">{title}</h2>
      {sub && <span className="basis-full md:basis-auto text-[13px] md:text-sm text-[#777]">{sub}</span>}
    </div>
  )
}

/** 확인 · 추정 딱지 — 확인은 초록, 추정은 보라, 미확인은 회색 */
export function ConfTag({ c, label }: { c?: string; label?: string }) {
  const m: Record<string, [string, string]> = {
    confirmed: ['확인', 'bg-[#eef8f1] text-[#1e8a3c]'],
    inferred: ['추정', 'bg-[#f1efff] text-[#5b4fd6]'],
    unverified: ['미확인', 'bg-[#f1f4f8] text-[#555]'],
    unknown: ['미확인', 'bg-[#f1f4f8] text-[#555]'],
  }
  const [def, cls] = m[c ?? 'confirmed'] ?? m.confirmed
  return <span className={'shrink-0 rounded px-[7px] text-[13px] leading-[22px] font-normal ' + cls}>{label ?? def}</span>
}

export function SourceLinks({ sources }: { sources?: Source[] }) {
  if (!sources || sources.length === 0) return null
  return (
    <div className="flex flex-wrap gap-x-2 gap-y-0.5 mt-1">
      {sources.map((s) => (
        <a
          key={s.url}
          href={s.url}
          target="_blank"
          rel="noreferrer noopener"
          className="text-xs text-(--color-accent) hover:underline"
          title={s.title}
        >
          {s.publisher || new URL(s.url).hostname}
        </a>
      ))}
    </div>
  )
}
