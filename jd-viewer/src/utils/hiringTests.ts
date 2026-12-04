// 채용 전형에 있는 테스트의 이름·설명. 어떤 공고에 무엇이 있는지는 서버가 본문의 전형 절차에서
// 찾아 `hiring_tests`(종류)·`hiring_process`(단계)로 실어 준다(backend/app/features/jobs/hiring_tests.py —
// 종류의 원본). 8765 통계 대시보드(catch_capture/servers/stats/static/app.js)도 같은 이름을 쓴다.
import type { HiringTestKind } from '../types'

export interface HiringTestMeta {
  name: string
  desc: string
}

/** 화면에 늘어놓는 순서도 이 순서다. */
export const HIRING_TESTS: Record<HiringTestKind, HiringTestMeta> = {
  coding: { name: '코딩테스트', desc: '알고리즘·코딩 시험' },
  assignment: { name: '과제', desc: '사전 과제·실무 과제 제출' },
  live: { name: '라이브 코딩', desc: '면접관과 함께 코딩·페어 프로그래밍' },
  aptitude: { name: '인적성검사', desc: '인적성·인성 검사, AI 역량검사·AI 면접' },
  written: { name: '필기시험', desc: '필기·전공·직무 시험' },
  presentation: { name: 'PT 면접', desc: '발표·프레젠테이션 면접' },
  english: { name: '영어 면접', desc: '영어 인터뷰·영어 테스트' },
  trial: { name: '체험·전환형', desc: '체험 근무·트라이얼, 인턴으로 일한 뒤 평가해 정규직 전환' },
}

export const HIRING_TEST_KINDS = Object.keys(HIRING_TESTS) as HiringTestKind[]

/** 알려진 종류만, 정해 둔 순서로, 한 번씩. 서버가 새 종류를 보내도 화면이 깨지지 않게 모르는 건 뺀다. */
export function knownKinds(kinds: readonly string[] | undefined): HiringTestKind[] {
  const set = new Set(kinds ?? [])
  return HIRING_TEST_KINDS.filter((k) => set.has(k))
}

/** 있다고 적힌 것 / 있을 수 있다고만 적힌 것으로 가른다(같은 종류가 둘 다면 '있다' 쪽). */
export function splitTests(tests: readonly { kind: string; maybe?: boolean }[] | undefined) {
  const sure = knownKinds(tests?.filter((t) => !t.maybe).map((t) => t.kind))
  const maybe = knownKinds(tests?.filter((t) => t.maybe).map((t) => t.kind)).filter((k) => !sure.includes(k))
  return { sure, maybe }
}

export const testNames = (kinds: readonly HiringTestKind[]) => kinds.map((k) => HIRING_TESTS[k].name).join(' · ')
