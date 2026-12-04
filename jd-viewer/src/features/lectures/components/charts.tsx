// 움직이는 코테 풀이 — 숫자를 표 대신 그림으로(2026-12-03 CEO: "수치는 사진이나 도표로 표현해주는게 훨씬 깔끔하다").
// 막대 하나 = 값 하나. 색은 dataviz 검사기 통과값만 쓴다: 데이터 #4f4a9e(한 계열), 상태 ✓ #1b7a44 · △ #d89200 · ✕ #c01a10
// (상태는 색만으로 말하지 않는다 — 막대 옆에 늘 아이콘 + 글자). 표는 '표로 보기' 로 그대로 남긴다.
import { useState } from 'react'

const BAR = '#4f4a9e'
const STATUS: Record<string, string> = { '✓': '#1b7a44', '△': '#d89200', '✕': '#c01a10' }
const nf = (v: number) => v.toLocaleString('ko-KR')
/** 초 — sec 가 없으면 '0.4초'·'7,500초 (약 2시간)' 글자의 첫 숫자 */
const secOf = (r: { sec?: number; time: string }) => r.sec ?? (Number((r.time.replace(/,/g, '').match(/[\d.]+/) ?? ['0'])[0]) || 1e-4)

/** 버전(자료구조·입력)마다 연산 횟수 — 연산 하나에 작은 막대그래프 하나(작은 여러 개). 값은 장면을 끝까지 돌려 센 것 = Java 와 같은 순서 */
export function OpsChart({ rows, labels }: { rows: { name: string; file?: string; ops: Record<string, number | undefined> }[]; labels: Record<string, string> }) {
  const keys = Object.keys(labels).filter((k) => rows.some((r) => (r.ops[k] ?? 0) > 0))
  if (!keys.length || rows.length < 2) return null
  return (
    <figure className="mt-4">
      <figcaption className="text-[15px] font-semibold text-[#272727]">버전마다 몇 번 했나 <span className="text-[13px] font-normal text-[#666]">· 같은 입력을 끝까지 돌려 센 횟수(막대가 길수록 일이 많아요)</span></figcaption>
      <div className="mt-3 grid gap-x-8 gap-y-5 sm:grid-cols-2">
        {keys.map((k) => {
          const max = Math.max(...rows.map((r) => r.ops[k] ?? 0), 1)
          return (
            <div key={k} className="min-w-0">
              <p className="text-[13px] font-semibold text-[#272727]">{labels[k]}</p>
              <ul className="mt-1.5 grid gap-1.5">
                {rows.map((r) => {
                  const v = r.ops[k]
                  return (
                    <li key={r.name} className="grid grid-cols-[minmax(0,128px)_minmax(0,1fr)] items-center gap-2" title={`${r.name} · ${labels[k]} ${v == null ? '안 셈' : nf(v) + '번'}`}>
                      <span className="truncate text-[13px] text-[#666]">{r.name}</span>
                      <span className="flex min-w-0 items-center gap-1.5">
                        {v ? <span className="h-3.5 rounded-r-[4px]" style={{ width: `${Math.max(2, (v / max) * 82)}%`, background: BAR }} /> : null}
                        <span className="shrink-0 font-mono text-[13px] tabular-nums text-[#272727]">{v == null ? <span className="text-[#767676]">안 셈</span> : nf(v)}</span>
                      </span>
                    </li>
                  )
                })}
              </ul>
            </div>
          )
        })}
      </div>
    </figure>
  )
}

interface NRow { n: string; text: string; time: string; icon: string; word: string; sec?: number; N?: number }

/** n 이 커지면 몇 초 걸리나 — 가로축은 10배씩(로그), 1초 선과 0.3초 선. 막대 색 = 판정(✓ △ ✕, 글자도 같이) */
export function SpeedChart({ title, rows, formulas }: { title: string; rows: NRow[]; formulas?: string[] }) {
  const [table, setTable] = useState(false)
  const secs = rows.map((r) => Math.max(secOf(r), 1e-4))
  const lo = Math.min(-3, Math.floor(Math.log10(Math.min(...secs))))
  const hi = Math.max(1, Math.ceil(Math.log10(Math.max(...secs))))
  const pos = (s: number) => ((Math.log10(Math.max(s, 1e-4)) - lo) / (hi - lo)) * 100
  const ticks = Array.from({ length: hi - lo + 1 }, (_, i) => lo + i)
  const tickLabel = (p: number) => (p < 0 ? `${10 ** p}`.replace(/^0\./, '0.') : nf(10 ** p)) + '초'
  return (
    <figure className="mt-5 min-w-0">
      <figcaption className="flex flex-wrap items-baseline gap-x-3">
        <span className="text-[15px] font-semibold text-[#272727]">{title}</span>
        <span className="text-[13px] text-[#666]">가로축은 한 칸에 10배씩 늘어요</span>
        <button type="button" onClick={() => setTable((t) => !t)} className="ml-auto text-[13px] text-[#3c377a] underline underline-offset-2">{table ? '그림으로 보기' : '표로 보기'}</button>
      </figcaption>
      {table ? (
        <div className="mt-2 overflow-x-auto">
          <table className="w-full min-w-[420px] border-collapse text-[15px]">
            <thead><tr>{['개수 n', '할 일', '걸리는 시간', '판정'].map((h) => <th key={h} className="border-b border-[#e2e2e2] py-2 pr-4 text-left text-[13px] font-normal text-[#666]">{h}</th>)}</tr></thead>
            <tbody>{rows.map((r) => <tr key={r.n}><td className="border-b border-[#eeeeee] py-2 pr-4">{r.n}</td><td className="border-b border-[#eeeeee] py-2 pr-4 tabular-nums">{r.text}</td><td className="border-b border-[#eeeeee] py-2 pr-4 tabular-nums">{r.time}</td><td className="border-b border-[#eeeeee] py-2 pr-4 font-semibold" style={{ color: STATUS[r.icon] }}>{r.icon} {r.word}</td></tr>)}</tbody>
          </table>
        </div>
      ) : (
        <div className="mt-3 grid grid-cols-[minmax(0,64px)_minmax(0,1fr)] gap-x-3">
          <div className="grid content-start">{rows.map((r) => <span key={r.n} className="flex h-7 items-center justify-end text-[13px] text-[#666]">{r.n}</span>)}</div>
          <div className="relative min-w-0">
            {rows.map((r) => (
              <div key={r.n} className="flex h-7 items-center" title={`${r.n}: ${r.text} → ${r.time} (${r.word})`}>
                <span className="h-4 shrink-0 rounded-r-[4px]" style={{ width: `${Math.max(1.5, pos(secOf(r)) * 0.8)}%`, background: STATUS[r.icon] ?? BAR }} />
                <span className="ml-1.5 min-w-0 truncate text-[13px] tabular-nums text-[#272727]"><b style={{ color: STATUS[r.icon] }}>{r.icon}</b> {r.time.split(' (')[0]}<span className="max-sm:hidden">{r.time.includes(' (') ? ' (' + r.time.split(' (')[1] : ''}</span></span>
              </div>
            ))}
            {/* 기준선 — 1초(실선)·0.3초(점선). 막대 폭은 축의 80% 에 맞춰 줄였으니 선도 같은 비율 */}
            <span aria-hidden className="pointer-events-none absolute inset-y-0 border-l-2 border-[#272727]" style={{ left: `${pos(1) * 0.8}%` }} />
            <span aria-hidden className="pointer-events-none absolute inset-y-0 border-l-2 border-dashed border-[#767676]" style={{ left: `${pos(0.3) * 0.8}%` }} />
            <div className="relative mt-1 h-5 border-t border-[#c4c4c4]" style={{ width: '80%' }}>
              {ticks.map((t, i) => (
                <span key={t} className={'absolute -translate-x-1/2 pt-0.5 text-[11px] whitespace-nowrap text-[#767676] ' + (i % 2 ? 'max-sm:hidden' : '')} style={{ left: `${((t - lo) / (hi - lo)) * 100}%` }}>{tickLabel(t)}</span>
              ))}
            </div>
          </div>
          <span />
          <p className="mt-2 text-[13px] text-[#666]">
            <span className="mr-1 inline-block h-3 w-0 border-l-2 border-[#272727] align-middle" /> 1초(보통 시간 제한) · <span className="mx-1 inline-block h-3 w-0 border-l-2 border-dashed border-[#767676] align-middle" /> 0.3초 · 막대 끝 = 이 크기에서 걸리는 시간
          </p>
        </div>
      )}
      {formulas && formulas.length > 0 && <details className="mt-1 text-[13px] text-[#666]"><summary className="cursor-pointer">계산식 보기</summary><p className="mt-1 font-mono">{formulas.join(' · ')}</p></details>}
    </figure>
  )
}
