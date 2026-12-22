import { useEffect } from 'react'
import { useAccount } from '../../features/account/hooks/useAccount'
import { MyPlan } from '../../features/home/components/plan/MyPlan'
import { navigate } from '../../utils/navigation'
import { absUrl, useSeo } from '../../utils/seo'

/** `/plan` — 내 합격 플랜(로그인한 사람만). 홈에 있던 '이번 주 서류 합격 플랜'을 따로 뺀 화면(시안 v4). */
export function PlanPage() {
  const { ready, user } = useAccount()
  useSeo({ title: '내 합격 플랜', description: '이번 주 서류 합격 플랜 — 이력서 고칠 곳·프로젝트·지원 큐·자동 지원',
           robots: 'noindex, nofollow', canonical: absUrl('/plan') })
  useEffect(() => {
    if (ready && !user) navigate('/login?next=/plan', { replace: true })
  }, [ready, user])
  return (
    <div data-scroll className="flex-1 min-h-0 overflow-auto bg-white">
      <MyPlan />
    </div>
  )
}
