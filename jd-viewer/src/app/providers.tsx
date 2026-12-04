import type { ReactNode } from 'react'
import { AccountContext, useAccountState } from '../features/account/hooks/useAccount'
import { PreferencesContext, usePreferencesState } from '../features/account/hooks/usePreferences'
import { JobBoardContext, useJobBoard } from '../features/jobs/hooks/useJobBoard'

/** 앱 전체가 같이 쓰는 상태 — 잡 리스트(헤더 건수와 JobsPage)와 로그인한 사람(머리의 내 정보·'내 지원에 담기'),
 *  그리고 그 사람의 관심 분야·맞춤순(채용공고 화면들이 '나에게 맞는 것부터' 줄 세운다).
 *  관심 분야는 로그인 상태를 읽어야 해서 AccountContext 안쪽에서 만든다. */
export function Providers({ children }: { children: ReactNode }) {
  const account = useAccountState()
  return (
    <AccountContext.Provider value={account}>
      <BoardProviders>{children}</BoardProviders>
    </AccountContext.Provider>
  )
}

function BoardProviders({ children }: { children: ReactNode }) {
  const prefs = usePreferencesState()
  const board = useJobBoard({ fit: prefs.active, rankOf: prefs.rankOfKey })
  return (
    <PreferencesContext.Provider value={prefs}>
      <JobBoardContext.Provider value={board}>{children}</JobBoardContext.Provider>
    </PreferencesContext.Provider>
  )
}
