import { useEffect, useId, useRef, useState } from 'react'
import { ReviewError, type AiCheck } from '../api'
import { AI_LEVEL_TEXT, aiCheckErrorText, calibrationLine, levelLine, numberFindings, segments, signalRows } from '../utils/aicheck'
import { SECTION_LABEL, type SectionKey, type Sections } from '../utils/sections'
import { alertText, hintText, pillLine } from './styles'

const READ: SectionKey[] = ['intro', 'career', 'project']

/**
 * AI 글 검사 — 누를 때만 돈다. 점검 횟수를 쓰지 않고 모델도 부르지 않는다(서버 규칙·숫자만, `aicheck.py`).
 * 수준 한 줄 · 문서 지표 표(값 · 논문 기준 사람/AI · ●/○) · 걸린 문장(글 속 강조 + 이유) · "참고 지표예요 · 판정이 아니에요".
 *
 * sections 를 주면 걸린 문장을 그 글 속에서 강조해 보이고(이력서 화면), 없으면 걸린 문장 목록만 보인다(폼 옆 상자).
 * textKey 가 검사 뒤에 바뀌면 '글이 바뀌었어요'를 단다(지난 결과를 지금 글의 결과처럼 보이지 않게).
 * 글·결과는 메모리에만 둔다(저장·기록 없음).
 */
export function AiCheckPanel({
  run,
  sections,
  textKey,
  title = 'AI 글 검사',
  buttonLabel = 'AI 글 검사',
  compact = false,
}: {
  run: () => Promise<AiCheck>
  sections?: Sections
  textKey?: string
  title?: string
  buttonLabel?: string
  compact?: boolean
}) {
  const id = useId()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState<{
    check: AiCheck
    key: string | undefined
  } | null>(null)
  const live = useRef(true)
  useEffect(() => {
    live.current = true
    return () => {
      live.current = false
    }
  }, [])

  const go = async () => {
    setBusy(true)
    setError('')
    const key = textKey
    try {
      const check = await run()
      if (live.current) setResult({ check, key })
    } catch (e) {
      if (live.current) setError(e instanceof ReviewError ? aiCheckErrorText(e.code, e.status) : aiCheckErrorText('', 0))
    } finally {
      if (live.current) setBusy(false)
    }
  }

  const c = result?.check
  const stale = !!result && result.key !== textKey
  return (
    <section aria-labelledby={`${id}-t`} className={`rounded-lg ${compact ? 'border border-(--color-border-soft) px-3 py-3' : 'bg-(--color-band) px-4 py-4'}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id={`${id}-t`} className="text-base font-bold text-(--color-text)">
          {title}
        </h3>
        <button type="button" onClick={() => void go()} disabled={busy} className={pillLine} aria-describedby={`${id}-h`}>
          {busy ? '검사하는 중…' : c ? '다시 검사' : buttonLabel}
        </button>
      </div>
      <p id={`${id}-h`} className={`mt-1 ${hintText}`}>
        AI 말투가 남았는지 규칙으로 바로 봐요. 점검 횟수를 쓰지 않고, 글은 저장하지 않아요.
      </p>
      <p role="status" aria-live="polite" className="sr-only">
        {busy ? '검사하는 중' : c ? `${levelLine(c)}. 걸린 문장 ${c.findings.length}개.` : ''}
      </p>
      {error && (
        <p role="alert" className={`mt-2 ${alertText}`}>
          {error}
        </p>
      )}
      {c && <AiCheckResult check={c} sections={sections} compact={compact} stale={stale} />}
    </section>
  )
}

/** 검사 결과(상태 없음) — 패널이 쓰고, 테스트가 바로 그린다. */
export function AiCheckResult({ check: c, sections, compact = false, stale = false }: { check: AiCheck; sections?: Sections; compact?: boolean; stale?: boolean }) {
  const numbering = numberFindings(c.findings)
  return (
    <div className="mt-3 space-y-3">
      {stale && <p className="break-keep border-l-2 border-(--color-text) pl-3 text-sm text-(--color-text)">검사한 뒤에 글이 바뀌었어요. 다시 검사하면 지금 글로 봐요.</p>}
      <p className="break-keep text-base font-medium text-(--color-text)">
        {c.level ? (
          <>
            AI 글 흔적 <span className="text-(--color-navy)">{AI_LEVEL_TEXT[c.level].word}</span>
            <span className="sr-only"> (3단계 중 {AI_LEVEL_TEXT[c.level].dots}단계)</span>
            <span className="text-sm font-normal text-(--color-muted)">
              {' '}
              · 문장 {c.n_sentences}개 기준
              {c.version_seq != null ? ` · v${c.version_seq}` : ''}
            </span>
          </>
        ) : (
          levelLine(c)
        )}
      </p>
      <p className="break-keep text-sm font-medium text-(--color-text)">참고 지표예요 · 판정이 아니에요.</p>

      {compact ? (
        <ul className="space-y-1.5" aria-label="문서 지표 — 이 글의 값과 논문 기준">
          {signalRows(c).map((r) => (
            <li key={r.id} className="text-[13px]">
              <span aria-hidden className={r.hit ? 'text-[#c0392b]' : 'text-(--color-muted)'}>
                {r.hit ? '●' : '○'}
              </span>{' '}
              <span className="text-(--color-text)">{r.label}</span> <span className="font-medium tabular-nums text-(--color-text)">{r.value}</span>
              {r.hit && <span className="sr-only"> AI 쪽</span>}
              <span className="block break-keep pl-4 text-(--color-muted)">
                {r.ref}
                {!r.used && ' · 보정에서 빼 둠'}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-0 border-collapse text-left text-[13px] sm:text-sm">
            <caption className="sr-only">문서 지표 — 이 글의 값과 논문 기준</caption>
            <thead>
              <tr className="border-b border-(--color-border-soft) text-(--color-muted)">
                <th scope="col" className="w-6 py-1 font-normal">
                  <span className="sr-only">AI 쪽 신호</span>
                </th>
                <th scope="col" className="py-1 pr-2 font-normal">
                  지표
                </th>
                <th scope="col" className="py-1 pr-2 font-normal">
                  이 글
                </th>
                <th scope="col" className="py-1 font-normal">
                  논문 기준
                </th>
              </tr>
            </thead>
            <tbody>
              {signalRows(c).map((r) => (
                <tr key={r.id} className="border-b border-(--color-border-soft) align-top last:border-0">
                  <td className="py-1.5">
                    <span aria-hidden className={r.hit ? 'text-[#c0392b]' : 'text-(--color-muted)'}>
                      {r.hit ? '●' : '○'}
                    </span>
                    <span className="sr-only">{r.hit ? 'AI 쪽' : '넘지 않음'}</span>
                  </td>
                  <th scope="row" className="break-keep py-1.5 pr-2 font-normal text-(--color-text)">
                    {r.label}
                    {!r.used && <span className="text-(--color-muted)"> (보정에서 빼 둠)</span>}
                  </th>
                  <td className="whitespace-nowrap py-1.5 pr-2 font-medium tabular-nums text-(--color-text)">{r.value}</td>
                  <td className="break-keep py-1.5 text-(--color-muted)">{r.ref}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {c.findings.length === 0 ? (
        <p className="text-sm text-(--color-muted)">문장 단서에 걸린 문장이 없어요.</p>
      ) : (
        <div className="space-y-3">
          <h4 className="text-sm font-bold text-(--color-text)">걸린 문장 {c.findings.length}개</h4>
          {sections && !compact && !stale && (
            <div className="space-y-3 rounded-lg bg-white px-3 py-3">
              {READ.filter((k) => c.findings.some((f) => f.section === k)).map((k) => (
                <div key={k}>
                  <p className="text-[13px] font-medium text-[#474747]">{SECTION_LABEL[k]}</p>
                  <p className="mt-1 whitespace-pre-wrap break-words text-sm leading-6 text-(--color-text)">
                    {segments(sections[k], c.findings, k, numbering).map((s, i) =>
                      s.finding ? (
                        <mark key={i} className="rounded-sm border-b-2 border-(--color-navy) bg-(--color-band) text-(--color-text)">
                          {s.text}
                          <sup aria-hidden className="ml-0.5 font-medium text-(--color-navy)">
                            {s.n}
                          </sup>
                          <span className="sr-only"> ({s.n}번 단서)</span>
                        </mark>
                      ) : (
                        <span key={i}>{s.text}</span>
                      ),
                    )}
                  </p>
                </div>
              ))}
            </div>
          )}
          <ol className="space-y-2" aria-label="걸린 문장과 이유">
            {c.findings.map((f, i) => (
              <li key={`${f.section}-${f.span_start}`} className="border-l-2 border-(--color-navy) pl-3">
                <p className="text-[13px] text-(--color-muted)">
                  <span className="font-medium text-(--color-navy)">{i + 1}</span> · {SECTION_LABEL[f.section]} · {f.label}
                </p>
                <p className="mt-0.5 break-words text-sm text-(--color-text)">“{f.quote}”</p>
                <p className="mt-0.5 break-keep text-[13px] text-(--color-text)">
                  {f.reason}
                  {f.matched && <span className="text-(--color-muted)"> (‘{f.matched}’)</span>}
                </p>
                {f.hint && <p className="break-keep text-[13px] text-(--color-muted)">{f.hint}</p>}
              </li>
            ))}
          </ol>
        </div>
      )}

      <p className="break-keep text-xs text-(--color-muted)">{c.note}</p>
      <p className="break-keep text-xs text-(--color-muted)">
        {calibrationLine(c)}. 근거: {c.sources.join(' · ')}. 논문은 에세이 기준이라 글머리표 이력서에서는 다르게 나올 수 있어요.
      </p>
    </div>
  )
}
