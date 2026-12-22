import { AUTO_APPLY } from './autoApply'

export const accountTabs = ([
  ['records', '지원 기록'],
  ['prefs', '관심 분야'],
  ['inbox', '메시지함'],
  ['account', '계정'],
  ['auto', '자동 지원'],
  ['resume', '이력서'],
  ['ai-check', 'AI 검사'],
] as const).filter(([key]) => AUTO_APPLY || key !== 'auto')

type Tab = typeof accountTabs[number][0]

export function accountTab(value: string | null) {
  return accountTabs.find(([key]) => key === value) ?? accountTabs[0]
}

export function tabQuery(from: Tab, to: Tab, id: string | null) {
  const shared = (from === 'resume' && to === 'ai-check') || (from === 'ai-check' && to === 'resume')
  return { tab: to === 'records' ? null : to, id: shared ? id : null, gap: null, view: null }
}
