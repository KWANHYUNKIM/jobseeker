import { useState, type ReactNode } from 'react'
import { onLinkClick } from '../../../../utils/navigation'
import type { Plan } from '../../../account/api'
import { composeAndWait, newEventKey, ReviewError, reviewApi } from '../../../resume-review/api'

type Item = NonNullable<Plan['findings']>['items'][number]
type Result = { busy: boolean; sentence: string | null; msg: string }

const IDLE: Result = { busy: false, sentence: null, msg: '' }

/**
 * ① 오른쪽 — 최근 AI 점검이 찾은 고칠 문장. 사실 확인 카드(kind 'ask_fact')는 suggestion 이 고친 문장이 아니라 물음이라,
 * 물음마다 답을 받아 기존 compose(답만 근거로 쓰고 C1~ 검증)로 '내 답으로 다시 쓴 문장'을 받는다 — 근거 없는 바꿔 쓰기는 하지 않는다.
 * '별로예요'는 점검 화면과 같은 반응(rejected)으로 보내고 이 화면에서 뺀다.
 */
export function FindingCard({ findings, resumeTo }: { findings: Plan['findings']; resumeTo: string }) {
  const [hidden, setHidden] = useState<number[]>([])
  const [i, setI] = useState(0)
  const [answers, setAnswers] = useState<Record<number, string[]>>({})
  const [results, setResults] = useState<Record<number, Result>>({})
  const items = (findings?.items ?? []).filter((x) => !hidden.includes(x.id))
  const at = Math.min(i, items.length - 1)
  const it: Item | undefined = items[at]

  if (!findings || !it) {
    return (
      <Box>
        <p className="py-3 text-sm text-[#444]">
          {findings ? '이번 점검의 고칠 문장을 다 보셨어요.' : '아직 끝난 AI 점검이 없어요.'} 점검을 받으면 고쳐 쓸 문장을 여기에 모아 드려요.{' '}
          <a href={resumeTo} onClick={onLinkClick(resumeTo)} className="font-bold text-(--color-navy) underline underline-offset-2">
            AI 점검 받기
          </a>
        </p>
      </Box>
    )
  }

  const ask = it.kind === 'ask_fact'
  const questions = ask ? it.suggestion.split('\n').map((q) => q.trim()).filter(Boolean) : []
  const mine = answers[it.id] ?? questions.map(() => '')
  const res = results[it.id] ?? IDLE
  const set = (r: Partial<Result>) => setResults((m) => ({ ...m, [it.id]: { ...(m[it.id] ?? IDLE), ...r } }))

  const compose = async () => {
    set({ busy: true, msg: '' })
    try {
      const c = await composeAndWait(it.id, mine.map((a) => a.trim()))
      if (c.sentence) set({ busy: false, sentence: c.sentence })
      else set({ busy: false, msg: c.dropped ? '답만으로는 문장을 만들지 못했어요. 한 일과 결과(숫자)를 조금 더 구체적으로 적어 주세요.' : 'AI가 아직 바빠요. 잠시 뒤 다시 눌러 주세요.' })
    } catch (e) {
      set({ busy: false, msg: e instanceof ReviewError && e.message ? e.message : '문장을 만들지 못했어요.' })
    }
  }
  const dislike = async () => {
    try {
      await reviewApi.react({ event_key: newEventKey(), item_id: it.id, job_id: findings.job_id, action: 'rejected' })
    } catch {
      /* 반응 저장이 실패해도 화면에서는 뺀다 — 다음 점검 때 다시 보일 뿐 */
    }
    setHidden((h) => [...h, it.id])
  }

  return (
    <Box count={items.length > 1 ? `${at + 1} / ${items.length}` : null}>
      <p className="rounded-lg bg-[#f7f7f7] px-3 py-2.5 text-sm leading-relaxed text-[#666] line-through decoration-[#c4c4c4]">{it.quote}</p>
      {ask ? (
        <div className="mt-1.5 space-y-1.5">
          {questions.map((q, k) => (
            <label key={q} className="block rounded-lg bg-[#f1f0f8] px-3 py-2 text-sm text-[#272727]">
              <span className="block text-[13px] font-medium">{q}</span>
              <input
                value={mine[k] ?? ''}
                maxLength={200}
                onChange={(e) => setAnswers((m) => ({ ...m, [it.id]: mine.map((a, j) => (j === k ? e.target.value : a)) }))}
                placeholder="내 답(한 일·쓴 기술·결과 숫자)"
                className="mt-1 h-8 w-full rounded-md border border-[#cfcbe8] bg-white px-2 text-[13px] outline-none focus:border-(--color-navy)"
              />
            </label>
          ))}
        </div>
      ) : (
        <p className="mt-1.5 rounded-lg bg-[#f1f0f8] px-3 py-2.5 text-sm leading-relaxed text-[#272727]">{it.suggestion}</p>
      )}
      {res.sentence && (
        <p className="mt-1.5 rounded-lg border border-dashed border-(--color-navy) bg-white px-3 py-2.5 text-sm leading-relaxed text-[#272727]">
          <small className="block text-[11.5px] text-[#999]">내 답으로 다시 쓴 문장</small>
          {res.sentence}
        </p>
      )}
      {it.reason && <p className="mt-2 text-[12.5px] text-[#666]">왜: {it.reason}</p>}
      {res.msg && <p className="mt-2 text-[12.5px] text-[#c0392b]" role="status">{res.msg}</p>}
      <div className="mt-2.5 flex flex-wrap gap-1.5">
        <a href={resumeTo} onClick={onLinkClick(resumeTo)} className="inline-flex h-[30px] items-center rounded-2xl bg-(--color-navy) px-3 text-[13px] font-medium text-white">
          이력서에서 이 문장 고치기
        </a>
        {ask && (
          <button
            type="button"
            disabled={res.busy || mine.some((a) => !a.trim())}
            onClick={() => void compose()}
            className="h-[30px] rounded-2xl border border-(--color-navy) px-3 text-[13px] text-(--color-navy) disabled:opacity-50"
          >
            {res.busy ? '문장 만드는 중…' : res.sentence ? '다른 표현' : '내 답으로 다시 쓰기'}
          </button>
        )}
        <button type="button" onClick={() => void dislike()} className="h-[30px] rounded-2xl border border-[#dcdcdc] px-3 text-[13px] text-[#666]">
          별로예요
        </button>
        {items.length > 1 && (
          <button type="button" onClick={() => setI((at + 1) % items.length)} className="h-[30px] rounded-2xl border border-[#dcdcdc] px-3 text-[13px] text-[#666]">
            다음 문장
          </button>
        )}
      </div>
    </Box>
  )
}

function Box({ children, count = null }: { children: ReactNode; count?: string | null }) {
  return (
    <div className="min-w-0 rounded-xl border border-(--color-border) bg-white px-[18px] py-4">
      <span className="mb-1.5 flex justify-between text-xs font-bold text-[#666]">
        AI 점검이 찾은 고칠 문장
        {count && <span className="font-normal text-[#999]">{count}</span>}
      </span>
      {children}
    </div>
  )
}
