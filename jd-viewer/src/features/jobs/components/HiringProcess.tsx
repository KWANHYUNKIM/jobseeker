// 공고 상세의 '채용 전형' 절 본문.
//
// 공고가 적은 순서를 그대로 번호 목록으로 그린다 — 위 '주요 업무·자격 요건' 목록과 같은 줄 규격
// (번호 칸 2.25rem · 위아래 14 · 1px #eef1f3). 맨 위 한 줄은 이 공고에 든 시험 요약.
// 처음 보는 단계(코딩테스트·컬처핏 인터뷰·레퍼런스 체크…)에는 오른쪽에 '준비 팁' 이 붙고, 누르면 그 줄
// 아래에 뜻·팁 세 개가 펼쳐진다(취업후기 › 전형별 준비의 원고). 한 번에 하나만 연다.
import { useState } from 'react'
import type { HiringStep, HiringTest, HiringTestKind } from '../../../types'
import { HIRING_TESTS, knownKinds, splitTests, testNames } from '../../../utils/hiringTests'
import type { StageKey } from '../../prep/api'
import { StageTip } from '../../prep/components/StageTip'
import { useStageGuide } from '../../prep/hooks/useStageGuide'

// 단계 이름에 이미 그 말이 있으면('실무 과제' 옆 '과제') 꼬리표를 달지 않는다 — 같은 말 두 번.
const squash = (s: string) => s.replace(/\s+/g, '').toLowerCase()
const ALIAS: Partial<Record<HiringTestKind, string[]>> = {
  coding: ['코딩테스트', 'codingtest', '코테'],
  assignment: ['과제', 'assignment'],
  live: ['라이브코딩', 'livecoding'],
  aptitude: ['인적성', '인성검사', '적성검사', 'skct', 'gsat'],
  written: ['필기', '직무테스트'],
  presentation: ['pt면접', '발표'],
  english: ['영어'],
}
function extraKinds(name: string, kinds: HiringTestKind[]): HiringTestKind[] {
  const n = squash(name)
  return kinds.filter((k) => !(ALIAS[k] ?? [squash(HIRING_TESTS[k].name)]).some((a) => n.includes(a)))
}

/** 서류·합격·입사처럼 누구나 아는 단계에는 팁을 달지 않는다 — 원고가 있는 갈래만. */
function tipStage(s: HiringStep, has: (k: string) => boolean): StageKey | null {
  const k = (s.stages ?? []).find(has) ?? knownKinds(s.tests).find(has)
  return (k as StageKey | undefined) ?? null
}

export function HiringProcess({ steps, tests, url }: { steps: HiringStep[] | undefined; tests: HiringTest[] | undefined; url: string }) {
  const guide = useStageGuide()
  const [open, setOpen] = useState<number | null>(null)
  const { sure, maybe } = splitTests(tests)
  const stepKinds = knownKinds((steps ?? []).flatMap((s) => s.tests))
  // 맨 위 요약: 단계에 든 시험 + 단계 밖에서 있다고 적힌 시험.
  const allSure = knownKinds([...stepKinds, ...sure])
  const restMaybe = maybe.filter((k) => !stepKinds.includes(k))
  const has = (k: string) => !!guide?.stages[k as StageKey]

  return (
    <div className="text-base text-[#272727]">
      {(allSure.length > 0 || restMaybe.length > 0) && (
        <dl className="flex flex-col gap-1 pb-[14px] border-b border-[#eef1f3]">
          {allSure.length > 0 && (
            <div className="grid grid-cols-[2.25rem_1fr] gap-x-2 leading-6">
              <dt className="text-[15px] font-medium text-[#474747]">시험</dt>
              <dd className="font-medium">{testNames(allSure)}</dd>
            </div>
          )}
          {restMaybe.length > 0 && (
            <div className="grid grid-cols-[2.25rem_1fr] gap-x-2 leading-6">
              <dt aria-hidden />
              <dd className="text-[#474747]">직무·상황에 따라 {testNames(restMaybe)} 추가</dd>
            </div>
          )}
        </dl>
      )}

      {steps && steps.length > 0 && (
        <ol>
          {steps.map((s, i) => {
            const extra = extraKinds(s.name, knownKinds(s.tests))
            const stage = tipStage(s, has)
            const isOpen = open === i && stage
            return (
              <li key={i} className="grid grid-cols-[2.25rem_1fr] gap-x-2 py-[14px] border-b border-[#eef1f3]">
                <span className="pt-px text-[15px] font-bold tabular-nums text-(--color-accent)">{String(i + 1).padStart(2, '0')}</span>
                <div className="min-w-0">
                  <div className="flex items-baseline gap-3">
                    <span className="min-w-0 flex-1 break-keep">
                      {s.name}
                      {extra.length > 0 && <span className="ml-2 text-sm text-[#474747]">{testNames(extra)}</span>}
                      {s.optional && extra.length === 0 && !/필요|선택|생략/.test(s.name) && (
                        <span className="ml-2 text-sm text-[#474747]">필요 시</span>
                      )}
                    </span>
                    {stage && (
                      <button
                        type="button"
                        aria-expanded={!!isOpen}
                        onClick={() => setOpen(isOpen ? null : i)}
                        className="shrink-0 inline-flex items-center gap-1 text-sm text-[#474747] hover:text-[#272727]"
                      >
                        준비 팁
                        <svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden className={isOpen ? 'rotate-180' : ''}>
                          <path d="M2 3.5 5 6.5 8 3.5" />
                        </svg>
                      </button>
                    )}
                  </div>
                  {isOpen && guide && <StageTip stage={stage} g={guide.stages[stage]} />}
                </div>
              </li>
            )
          })}
        </ol>
      )}

      <p className="mt-3 text-sm text-[#767676]">
        공고 본문에 적힌 전형을 옮겨 온 것이에요. 실제 일정과 순서는{' '}
        {url ? (
          <a href={url} target="_blank" rel="noopener noreferrer" className="text-[#474747] underline underline-offset-2 hover:text-[#272727]">
            원본 공고
          </a>
        ) : (
          '원본 공고'
        )}
        에서 확인하세요.
      </p>
    </div>
  )
}
