/**
 * 맞는 회사 카드의 화면 문구 — 점수·퍼센트·합격 낱말 없이, 개수와 세 단계 문장만.
 * 금지 낱말 검사(`BANNED`)는 테스트가 이 파일의 모든 문구에 건다.
 */
import type { FitCard, FitList } from './api'

export const TITLE = '이 이력서와 맞는 회사'
export const EMPTY_TEXT = '지금 권할 공고가 없습니다'
export const BANNED = /부족해요|합격|붙을|확률|점수|%|퍼센트|보장|유리|놓치지|지금 지원하세요|상위\s*\d/

const SECTION_LABEL: Record<string, string> = { intro: '소개', career: '경력', project: '프로젝트', skill: '기술' }
export function sectionLabel(s: string): string {
  return SECTION_LABEL[s] ?? ''
}

/** 마감은 날짜만(카운트다운·급한 색 없음 — R1_uiux §4). */
export function deadlineText(p: FitCard['posting']): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(p.deadline ?? '')
  return m ? `마감 ${m[2]}-${m[3]}` : ''
}

const COLD: Record<string, string> = {
  few_stacks: '기술 칸에 쓰는 기술 이름을 3개 이상 적어 주세요.',
  short_experience: '경력·프로젝트 칸을 조금 더 적어 주세요(합쳐 200자 이상).',
}
export function coldLines(codes: string[]): string[] {
  return codes.map((c) => COLD[c]).filter((x): x is string => !!x)
}

const FILTER_LABEL: Record<string, string> = { career: '경력', role: '관심 직군', region: '관심 지역' }
/** 이력서·관심 분야로 건 필터를 말해 준다(잘못 읽은 경력이 공고를 말없이 숨기지 않게 — R1_ranking §3 끝). */
export function filtersText(on: string[]): string {
  const names = on.map((k) => FILTER_LABEL[k]).filter(Boolean)
  return names.length ? `모집중 공고 중 ${names.join(' · ')}에 맞는 것에서 골랐어요.` : '모집중 공고에서 골랐어요.'
}

/** 목록 위 한 줄 요약(스크린 리더 알림에도 쓴다). */
export function summaryText(list: FitList | null, visible: number): string {
  if (!list) return ''
  if (list.status === 'no_version') return ''
  if (list.status === 'cold') return '이력서 글이 조금 더 있어야 맞는 회사를 찾을 수 있어요.'
  if (!visible) return EMPTY_TEXT
  return `맞는 회사 ${visible}곳을 찾았어요.`
}

export function visibleCards(cards: FitCard[], hidden: ReadonlySet<number>): FitCard[] {
  return cards.filter((c) => !hidden.has(c.position))
}

/** 단계 표시 점 — 많이 ●●● · 꽤 ●●○ · 일부 ●○○ (글자 라벨과 같이 쓴다, 점만으로 뜻을 전하지 않는다). */
export function bandDots(b: FitCard['band']): string {
  return b === 'high' ? '●●●' : b === 'mid' ? '●●○' : '●○○'
}
