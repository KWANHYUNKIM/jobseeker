import type { PeerQuart, Peers } from './api'

/** 비율은 '10명 중 몇 명'으로 — 이 화면은 % 를 쓰지 않는다(gap/utils GAP_BANNED). */
const ten = (pct: number) => `10명 중 ${Math.round(pct / 10)}명`

const SCOPE: Record<Peers['scope'], string> = { company: '이 회사 같은 직무', family_hire: '같은 직무군·채용 형태', family: '같은 직무군' }

/** 붙은 사람들 사이 내 자리 — 양 끝은 '대부분보다'로(‘10명 중 0명보다 높아요’ 같은 말을 내지 않는다). */
function rank(above: number): string {
  if (above <= 5) return '붙은 사람 대부분보다 낮아요'
  if (above >= 95) return '붙은 사람 대부분보다 높아요'
  return `붙은 사람 ${ten(above)}보다 높아요`
}

function Row({ name, q, mine, above, fmt }: { name: string; q: PeerQuart; mine: number | null; above: number | null; fmt: (n: number) => string }) {
  return <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5 py-2">
    <span className="text-sm font-semibold">{name}</span>
    <span className="text-sm">
      가운데 <b>{fmt(q.p50)}</b> <span className="text-(--color-muted)">(절반이 {fmt(q.p25)}~{fmt(q.p75)} · {q.n}명)</span>
    </span>
    {mine != null && above != null && <span className="w-full break-keep text-[13px] text-(--color-muted)">
      내 이력서 {fmt(mine)} → {rank(above)}
    </span>}
  </div>
}

export function PeerCard({ peers }: { peers: Peers }) {
  const gpa = (n: number) => n.toFixed(2)
  const toeic = (n: number) => String(Math.round(n))
  return <section className="rounded-xl border border-(--color-border) px-4 py-3" aria-labelledby="peer-head">
    <h3 id="peer-head" className="text-base font-bold">붙은 사람들의 스펙</h3>
    <p className="mt-0.5 break-keep text-[13px] text-(--color-muted)">
      {SCOPE[peers.scope]} ({peers.label}) · 서류 이상 붙은 글 {peers.n}건
      {peers.years && ` · 주로 ${peers.years[0]}~${peers.years[1]}년 글`}
    </p>
    <div className="mt-2 divide-y divide-(--color-border-soft)">
      {peers.gpa && <Row name="학점(4.5)" q={peers.gpa} mine={peers.mine.gpa} above={peers.mine.gpaAbove} fmt={gpa} />}
      {peers.toeic && <Row name="토익" q={peers.toeic} mine={peers.mine.toeic} above={peers.mine.toeicAbove} fmt={toeic} />}
      {peers.intern != null && <div className="flex justify-between py-2 text-sm"><span className="font-semibold">인턴 경험</span><span>{ten(peers.intern)}</span></div>}
      {peers.certs.length > 0 && <div className="py-2">
        <span className="text-sm font-semibold">자주 가진 자격증</span>
        <ul className="mt-1.5 flex flex-wrap gap-1.5">
          {peers.certs.map(([name, , pct]) => {
            const have = peers.mine.certs.includes(name)
            return <li key={name} className={`rounded-full border px-2.5 py-0.5 text-[13px] ${have ? 'border-(--color-navy) font-semibold' : 'border-(--color-border)'}`}>
              {have && <span aria-hidden>✓ </span>}{name} · {ten(pct)}{have && <span className="sr-only"> (내 이력서에 있음)</span>}
            </li>
          })}
        </ul>
      </div>}
    </div>
    <p className="mt-2 break-keep text-xs text-(--color-muted)">취업 카페에 본인이 올린 스펙이라 붙은 사람이 더 많이 올려요. 통과를 예측하는 숫자가 아니라 참고 분포예요.</p>
  </section>
}
