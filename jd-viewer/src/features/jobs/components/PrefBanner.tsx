import { useAccount } from '../../account/hooks/useAccount'
import { usePreferences } from '../../account/hooks/usePreferences'
import { hasPrefs, prefSummary } from '../../account/utils/preferences'
import { navigate } from '../../../utils/navigation'

const PREFS_PATH = '/me?tab=prefs'

/**
 * 공고 화면 위의 한 줄 — 관심 분야로 보는 중이면 그 조건과 '전체 보기', 꺼 두었으면 '관심 분야로 보기',
 * 아직 안 적었으면 적으러 가는 길. 로그인 안 한 사람에게는 로그인하면 된다는 것만 알린다.
 */
export function PrefBanner({ className = '' }: { className?: string }) {
  const { ready, user } = useAccount()
  const { prefs, loaded, active, setActive } = usePreferences()
  if (!ready || !loaded) return null
  const box = `flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl border px-4 py-3 text-[15px] ${className}`
  const link = 'font-bold text-[#272727] underline underline-offset-2 hover:text-(--color-accent-deep) active:text-(--color-accent-deep)'

  if (!user) {
    return (
      <p className={`${box} border-[#e2e2e2] bg-[#f7f9fa] text-[#444]`}>
        로그인하고 관심 분야를 적어 두면 공고가 처음부터 그 분야로 보여요.
        <button type="button" className={link} onClick={() => navigate(`/login?next=${encodeURIComponent(PREFS_PATH)}`)}>로그인</button>
      </p>
    )
  }
  if (!hasPrefs(prefs)) {
    return (
      <p className={`${box} border-[#e2e2e2] bg-[#f7f9fa] text-[#444]`}>
        관심 분야(직군·경력·지역·규모·기술)를 적어 두면 공고가 그쪽으로 보여요.
        <button type="button" className={link} onClick={() => navigate(PREFS_PATH)}>관심 분야 적기</button>
      </p>
    )
  }
  return active ? (
    <p className={`${box} border-[#3c377a] bg-[#f1f0f8] text-[#272727]`} role="status">
      <span className="font-bold text-[#3c377a]">내 관심 분야로 보는 중</span>
      <span>{prefSummary(prefs)}</span>
      <span className="ml-auto flex gap-3">
        <button type="button" className={link} onClick={() => setActive(false)}>전체 보기</button>
        <button type="button" className={link} onClick={() => navigate(PREFS_PATH)}>바꾸기</button>
      </span>
    </p>
  ) : (
    <p className={`${box} border-[#e2e2e2] bg-white text-[#444]`}>
      전체 공고를 보는 중이에요.
      <button type="button" className={link} onClick={() => setActive(true)}>내 관심 분야로 보기</button>
      <span className="text-[#666]">({prefSummary(prefs)})</span>
    </p>
  )
}
