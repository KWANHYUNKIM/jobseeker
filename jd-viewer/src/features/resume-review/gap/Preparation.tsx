import { advice, coverage, plan } from '../ai-check/policy'
import { useEffect, useState } from 'react'
import { fetchJob } from '../../jobs/api'
import type { HiringStep } from '../../../types'
import type { GapView, GapLine } from './api'

/** 근거 비율 — 확인 · 미확인 · 보류를 한 막대에 나눠 그린다(분모에 보류도 넣는다). */
export function Coverage({ lines, label }: { lines: GapLine[]; label: string }) {
  const { met, unknown, percent } = coverage(lines)
  const missing = lines.length - met - unknown
  return <div>
    <div className="flex items-baseline justify-between gap-2">
      <span className="text-sm font-bold">{label}</span>
      <strong data-coverage={label} className="text-2xl font-bold tabular-nums text-(--color-navy)">{percent === null ? '산정 보류' : percent + '%'}</strong>
    </div>
    {percent !== null && <>
      <div role="progressbar" aria-label={label + ' 근거 비율'} aria-valuemin={0} aria-valuemax={lines.length} aria-valuenow={met}
        className="mt-1.5 flex h-2.5 gap-0.5 overflow-hidden rounded-full bg-[#ececf3]">
        {met > 0 && <span className="bg-(--color-navy)" style={{ flexGrow: met }} />}
        {missing > 0 && <span className="bg-[#d6d6e2]" style={{ flexGrow: missing }} />}
        {unknown > 0 && <span style={{ flexGrow: unknown, background: 'repeating-linear-gradient(135deg,#d6d6e2 0 3px,#fff 3px 6px)' }} />}
      </div>
      <p className="mt-1.5 text-[13px] tabular-nums text-(--color-muted)">전체 {lines.length}개 중 근거 확인 {met} · 미확인 {missing} · 판단 보류 {unknown}</p>
    </>}
  </div>
}

/** 공고에 적힌 전형 순서 — 공고에 없거나 못 받으면 아무것도 그리지 않는다(빈 칸을 남기지 않는다). */
export function HiringSteps({ view, card = false }: { view: GapView; card?: boolean }) {
  const key = view.posting?.key
  const [steps, setSteps] = useState<HiringStep[]>([])
  useEffect(() => {
    if (!key) return
    const controller = new AbortController()
    fetchJob(key, controller.signal).then(job => {
      if (!controller.signal.aborted) setSteps(job?.hiring_process ?? [])
    }).catch(() => {})
    return () => controller.abort()
  }, [key])
  if (!steps.length) return null
  const { topic } = plan(view)
  let interviews = 0
  return <section aria-labelledby="gap-steps" className={card ? 'rounded-xl border border-(--color-border) bg-white px-[18px] py-4' : ''}>
    <h3 id="gap-steps" className="text-base font-bold">전형 순서와 준비</h3>
    <ol className="mt-3 space-y-3">
      {steps.map((step, i) => <li key={i} className="grid grid-cols-[24px_minmax(0,1fr)] gap-x-2.5 text-sm">
        <span aria-hidden className="grid size-6 place-items-center rounded-full bg-[#f0eff8] text-xs font-bold text-(--color-navy)">{i + 1}</span>
        <div className="min-w-0 break-keep"><strong className="font-medium">{step.name}{step.optional && ' · 필요 시'}</strong>
          <p className="mt-0.5 text-[13px] leading-relaxed text-(--color-muted)">{advice(step, topic, /면접|인터뷰|interview/i.test(step.name) ? ++interviews : 0)}</p></div>
      </li>)}
    </ol>
  </section>
}

const CERT = /자격증|기사\b|기사\(|certif|license/i

/** 서랍(공고 카드에서 연 AI 검사) 요약 — 근거 비율 · 먼저 볼 요건 · 전형 순서. */
export function Preparation({ view, onLine }: { view: GapView; onLine: (hash: string) => void }) {
  const { required, preferred, focus, focusTopic, project, study } = plan(view)
  return <section aria-label="공고별 지원 준비" className="space-y-5 text-(--color-text)">
    {!view.verdict && <div className="rounded-2xl border border-(--color-border) bg-white p-4 sm:p-5">
      <h3 className="text-base font-bold">이력서에서 근거를 찾은 비율</h3>
      <p className="mt-0.5 text-[13px] text-(--color-muted)">판단 보류도 분모에 넣어요. 합격 가능성을 뜻하지 않아요.</p>
      <div className="mt-4 grid gap-5 sm:grid-cols-2">
        <Coverage lines={required} label="필수 요건" />
        <Coverage lines={preferred} label="우대 사항" />
      </div>
    </div>}
    {focus && <div className="rounded-2xl bg-(--color-band) p-4 text-sm sm:p-5">
      <p className="text-[13px] font-bold text-(--color-navy)">먼저 채울 {focus.kind === 'required' ? '필수 요건' : '우대 사항'}</p>
      <p className="mt-1 break-keep text-base font-bold">{focus.text}</p>
      {CERT.test(focus.text) ? <dl className="mt-3 grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-2 break-keep leading-relaxed">
        <dt className="font-medium text-(--color-muted)">취득 계획</dt><dd>다음 시험 회차와 접수일을 확인하고, 이력서 자격 칸에 '취득 예정(시기)'으로 적으세요.</dd>
        <dt className="font-medium text-(--color-muted)">대체 증빙</dt><dd>같은 지식을 실제로 쓴 경력·프로젝트 문장 한 줄을 적어 두면 자격증이 없어도 근거가 돼요.</dd>
      </dl> : <dl className="mt-3 grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-2 break-keep leading-relaxed">
        <dt className="font-medium text-(--color-muted)">이력서</dt><dd>관련 경험이 있다면 본인 역할과 선택 이유, 검증한 결과를 적으세요.</dd>
        <dt className="font-medium text-(--color-muted)">포트폴리오</dt><dd>{project ? project.title + ' — ' + project.doneWhen : (focusTopic ? focusTopic + ' 사례' : '이 요건을 보여 줄 사례') + ' 하나에 코드나 데모 링크와 결과를 첨부하세요.'}</dd>
        <dt className="font-medium text-(--color-muted)">학습</dt><dd>{study || (focusTopic ? focusTopic + ' 관련 ' : '') + '예제를 재현한 뒤 조건을 하나 바꿔 결과 차이를 기록하세요.'}</dd>
      </dl>}
      <button type="button" className="mt-3 min-h-11 font-bold text-(--color-navy) underline underline-offset-2 sm:min-h-0" onClick={() => onLine(focus.hash)}>이 요건의 작성 가이드 열기 →</button>
    </div>}
    <HiringSteps view={view} />
  </section>
}
