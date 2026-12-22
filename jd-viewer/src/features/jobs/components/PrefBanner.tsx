import { useAccount } from '../../account/hooks/useAccount'
import { usePreferences } from '../../account/hooks/usePreferences'
import { hasPrefs, prefSummary } from '../../account/utils/preferences'
import type { CompanySize } from '../../../types'
import { navigate } from '../../../utils/navigation'
import { useJobBoardContext } from '../hooks/useJobBoard'

const PREFS_PATH = '/me?tab=prefs'
const BASIS: Record<string, string> = {
  'resume+prefs': '관심 분야 + 내 이력서',
  prefs: '관심 분야',
  resume: '내 이력서',
}

/**
 * 잡 리스트 위의 한 줄 — 맞춤순(관심 분야 + 이력서, 임베딩)으로 보는 중이면 그 기준과 끄기·거르기,
 * 꺼 두었으면 다시 켜기, 아직 기준이 없으면 적으러 가는 길. 맞춤순은 공고를 숨기지 않고 순서만 바꾼다.
 */
export function PrefBanner({ className = '' }: { className?: string }) {
  const { ready, user } = useAccount()
  const p = usePreferences()
  const board = useJobBoardContext()
  if (!ready || !p.loaded) return null
  const box = `flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl border px-4 py-3 text-[15px] ${className}`
  const link = 'font-bold text-[#272727] underline underline-offset-2 hover:text-(--color-accent-deep) active:text-(--color-accent-deep)'

  if (!user) {
    return (
      <p className={`${box} border-[#e2e2e2] bg-[#f7f9fa] text-[#444]`}>
        로그인하고 관심 분야나 이력서를 적어 두면 나에게 맞는 공고부터 보여요.
        <button type="button" className={link} onClick={() => navigate(`/login?next=${encodeURIComponent(PREFS_PATH)}`)}>로그인</button>
      </p>
    )
  }
  if (p.basis === 'none') {
    return (
      <p className={`${box} border-[#e2e2e2] bg-[#f7f9fa] text-[#444]`}>
        관심 분야(직군·경력·지역·규모·기술)나 이력서를 적어 두면 나에게 맞는 공고부터 보여요.
        <button type="button" className={link} onClick={() => navigate(PREFS_PATH)}>관심 분야 적기</button>
      </p>
    )
  }

  // '관심 분야만 보기' — 맞춤순과 별개로, 원할 때만 칩 필터로 거른다
  const onlyMine = () => {
    const x = p.prefs
    if (!x) return
    board.setFilter((f) => ({
      ...f,
      roles: new Set(x.roles),
      careers: new Set(x.careers),
      regions: new Set(x.regions),
      sizes: new Set(x.sizes as CompanySize[]),
      stacks: new Set(x.stacks),
    }))
  }
  const summary = hasPrefs(p.prefs) ? prefSummary(p.prefs) : ''

  if (!p.active) {
    return (
      <p className={`${box} border-[#e2e2e2] bg-white text-[#444]`}>
        기본 순서로 보는 중이에요.
        <button type="button" className={link} onClick={() => p.setActive(true)}>나에게 맞는 순으로 보기</button>
      </p>
    )
  }
  return (
    <p className={`${box} border-[#3c377a] bg-[#f1f0f8] text-[#272727]`} role="status">
      <span className="font-bold text-[#3c377a]">{board.fitOn ? '나에게 맞는 순으로 보는 중' : '검색어가 있어 관련도 순으로 보는 중'}</span>
      <span>기준: {BASIS[p.basis] ?? p.basis}{summary ? ` · ${summary}` : ''}</span>
      <span className="ml-auto flex flex-wrap gap-3">
        <button type="button" className={link} onClick={() => p.setActive(false)}>기본 순서로</button>
        {hasPrefs(p.prefs) && (
          <button type="button" className={link} onClick={onlyMine}>관심 분야만 보기</button>
        )}
        <button type="button" className={link} onClick={() => navigate(PREFS_PATH)}>바꾸기</button>
      </span>
    </p>
  )
}
