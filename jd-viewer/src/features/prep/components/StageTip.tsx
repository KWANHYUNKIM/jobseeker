// 공고 상세의 전형 단계 아래에 펼치는 짧은 준비 팁 — 뜻 한 줄 + 조심할 점 둘 + 준비 둘 + 더 보기.
import { onLinkClick } from '../../../utils/navigation'
import { paths } from '../../../utils/urls'
import type { StageGuide, StageKey } from '../api'

export function StageTip({ stage, g }: { stage: StageKey; g: StageGuide }) {
  const to = paths.careersPrep(stage)
  const prep = g.plan.length ? g.plan.slice(0, 2).map((p) => `${p.when}: ${p.do}`) : g.tips.slice(0, 2)
  return (
    <div className="mt-3 text-[15px] leading-6 text-[#474747]">
      <p>{g.what}</p>
      <Row label="조심할 점" xs={g.pitfalls.slice(0, 2).map((p) => p.point)} />
      <Row label="준비" xs={prep} />
      <a href={to} onClick={onLinkClick(to)} className="mt-2 inline-block text-sm text-[#272727] underline underline-offset-2 hover:text-(--color-accent)">
        {g.name} 더 보기 — 떨어지는 이유·준비 순서·선생님
      </a>
    </div>
  )
}

function Row({ label, xs }: { label: string; xs: string[] }) {
  if (!xs.length) return null
  return (
    <div className="mt-2 grid grid-cols-[4.5rem_1fr] gap-x-2">
      <span className="text-sm leading-6 text-[#767676]">{label}</span>
      <ul className="flex flex-col gap-1">
        {xs.map((x, i) => (
          <li key={i}>{x}</li>
        ))}
      </ul>
    </div>
  )
}
