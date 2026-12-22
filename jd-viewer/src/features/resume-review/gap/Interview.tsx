import { useState } from 'react'
import type { GapMark, InterviewKind, InterviewQ } from './api'
import type { MarkFn } from './GapView'
import { markOf } from './utils'
import { pillLine } from '../components/styles'

const KIND: Record<InterviewKind, string> = { verify: '서류 약점 검증', tech: '기술 꼬리 질문', culture: '컬처핏' }
const FIRST = 3
const MOBILE_FIRST = 2
const interviewRef = (q: InterviewQ) => `interview:${q.id}`

export function InterviewPrep({ items, marks, busy, onMark }: { items: InterviewQ[]; marks: GapMark[]; busy: boolean; onMark: MarkFn }) {
  const [all, setAll] = useState(false)
  if (!items.length) return null
  const shown = all ? items : items.slice(0, FIRST)
  const more = items.length - (all ? items.length : FIRST)
  const done = items.filter((q) => markOf(marks, q.hash, 'line', interviewRef(q))?.status === 'done').length
  return (
    <section aria-labelledby="interview-head" className="mt-8">
      <h3 id="interview-head" className="text-lg font-bold text-(--color-text)">
        면접 예상 질문 <span className="text-sm font-normal text-(--color-muted)">연습 {done}/{items.length}</span>
      </h3>
      <p className="mt-1 break-keep text-[13px] text-(--color-muted)">서류에서 약한 줄은 면접에서 가장 먼저 확인해요. 이력서에 쓴 줄은 꼬리 질문으로 이어져요.</p>
      <ol className="mt-3 space-y-3">
        {shown.map((q, i) => {
          const st = markOf(marks, q.hash, 'line', interviewRef(q))?.status
          const next = st === 'doing' ? 'done' : st === 'done' ? 'todo' : 'doing'
          return (
            <li key={q.id} className={`${i >= MOBILE_FIRST && !all ? 'max-sm:hidden ' : ''}rounded-xl border border-(--color-border) bg-white p-4`}>
              <p className="text-[13px] font-bold text-(--color-navy)">{KIND[q.kind]}</p>
              <p className="mt-1 break-keep text-[15px] font-medium leading-relaxed text-(--color-text)">{q.q}</p>
              <p className="mt-1 break-keep text-[13px] leading-normal text-(--color-muted)">{q.tip}</p>
              {q.follow.length > 0 && (
                <details className="mt-2">
                  <summary className="cursor-pointer text-[13px] text-(--color-text)">꼬리 질문 {q.follow.length}개</summary>
                  <ul className="mt-1 list-disc space-y-0.5 pl-5 text-[13px] text-(--color-text)">
                    {q.follow.map((f) => <li key={f} className="break-keep">{f}</li>)}
                  </ul>
                </details>
              )}
              <div className="mt-3 flex items-center gap-2">
                <button type="button" disabled={busy} className={pillLine} onClick={() => void onMark(q.hash, q.lineKind, 'line', interviewRef(q), next)}>
                  {st === 'doing' ? '연습 끝냄' : st === 'done' ? '다시 연습' : '연습 시작'}
                </button>
                {st && st !== 'todo' && <span className="text-[13px] text-(--color-muted)">{st === 'done' ? '연습했어요' : '연습 중'}</span>}
              </div>
            </li>
          )
        })}
      </ol>
      {!all && items.length > MOBILE_FIRST && (
        <button type="button" className={`${pillLine} mt-3 ${more > 0 ? '' : 'sm:hidden'}`} onClick={() => setAll(true)}>
          질문 더 보기
        </button>
      )}
    </section>
  )
}
