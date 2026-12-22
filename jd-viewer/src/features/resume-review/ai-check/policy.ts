import type { GapView, GapLine } from '../gap/api'
import type { HiringStep } from '../../../types'

export function coverage(lines: Pick<GapLine, 'status'>[]) {
  const met = lines.filter(l => l.status === 'met').length
  const unknown = lines.filter(l => l.status === 'unknown').length
  const percent = lines.length ? Math.round(100 * met / lines.length) : null
  return { met, unknown, percent }
}

export function advice(step: HiringStep, topic: string, interviewNo = 1) {
  const name = [step.name, ...step.tests, ...(step.stages ?? [])].join(' ')
  if (interviewNo > 1 && /면접|인터뷰|interview/i.test(name)) return '협업·갈등 상황 하나를 골라 내가 한 일과 달라진 점을 상황·과제·행동·결과 순서로 2분 안에 말해 보세요.'
  if (/코딩|coding|live/i.test(name)) return '시간을 정해 문제를 풀고 경계값 테스트와 시간 복잡도를 말로 설명해 보세요.'
  if (/과제|assignment|포트폴리오/i.test(name)) return topic + ' 관련 기능 하나를 구현하고 README에 실행법, 실패 사례, 테스트 결과를 남기세요.'
  if (/서류|지원서|resume/i.test(name)) return topic + ' 경험을 문제 → 내가 선택한 방법 → 확인한 결과 순으로 한 문장에 담으세요.'
  if (/인성|문화|컬처|culture/i.test(name)) return '팀에서 의견이 갈린 상황을 골라 합의 과정과 이후 달라진 점을 설명하세요.'
  if (/면접|인터뷰|technical|interview/i.test(name)) return topic + ' 관련 설계에서 대안 두 가지를 비교하고 선택 근거와 한계를 90초 안에 설명해 보세요.'
  return '공고 원문에서 이 단계의 일정과 제출물, 별도 안내 여부를 확인하세요.'
}

/** 협업 도구 — 면접 준비 주제로 고르지 않는다(백엔드 공고의 1차 면접 주제가 'Git 설계'가 되지 않게). */
const TOOLS = /^(git|github|gitlab|jira|slack|notion|confluence|figma|docker hub)$/i

export function plan(view: Pick<GapView, 'lines' | 'projects'>) {
  const counted = (l: GapLine) => l.type !== 'soft' && l.type !== 'info'
  const required = view.lines.filter(l => l.kind === 'required' && counted(l))
  const preferred = view.lines.filter(l => l.kind === 'preferred' && counted(l))
  // 필수 항목을 먼저 확인하고 같은 분류 안에서는 근거가 없는 항목을 우선한다.
  const priority = (lines: GapLine[]) => lines.find(l => l.status === 'missing') ?? lines.find(l => l.status === 'unknown')
  const focus = priority(required) ?? priority(preferred)
  const core = required.flatMap(l => (l.status === 'met' && !l.evidenceOnly ? l.stacksMet : [])).find(s => !TOOLS.test(s))
  const topic = focus?.stacksMissing.find(s => !TOOLS.test(s)) || focus?.stacksMet.find(s => !TOOLS.test(s)) || core || '지원 직무'
  const focusTopic = focus?.stacksMissing[0] || focus?.stacksMet[0] || focus?.gist?.replace(/\s*\((필수|우대)\)$/, '') || null
  const project = view.projects.find(p => focus && p.covers.includes(focus.hash))
  const study = focus?.guide?.study.steps[0]?.text
  return { required, preferred, focus, focusTopic, topic, project, study }
}
