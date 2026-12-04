import { CompanyMark } from '../../../components/ui'
import { ddayLabel, shortTitle } from '../utils'

/**
 * 메인 화면의 작은 회사 칸(130px) — 트렌드 Pick 직무 탭에서 시작해 회사 유형별이 같이 쓴다.
 * 로고 32 · 회사 이름 · 지금 공고 하나(두 줄) · 오른쪽 위 D-day(없으면 상시). 그림자 없는 평평한 칸.
 */
export function MiniCompanyCard({
  name,
  logo,
  dday,
  title,
  onOpen,
  active = false,
  wide = false,
  className = '',
}: {
  name: string
  logo: string | null
  dday: number | null
  title: string
  onOpen: () => void
  active?: boolean
  /** 가로로 긴 워드마크를 그대로(CompanyMark wide) */
  wide?: boolean
  className?: string
}) {
  return (
    <button
      type="button"
      onClick={onOpen}
      aria-expanded={active || undefined}
      className={
        'home-press relative min-w-0 text-left h-[130px] rounded-2xl border bg-white px-[17px] pt-[15px] hover:border-[#272727] focus-visible:outline-2 focus-visible:outline-(--color-accent) ' +
        (active ? 'border-[#272727] ' : 'border-[#e2e8ec] ') +
        // 버튼은 내용을 세로 가운데에 두어 제목 줄 수에 따라 이름 높이가 칸마다 달라진다 — wide 칸은 위에 붙인다
        (wide ? 'flex flex-col justify-start ' : '') +
        className
      }
    >
      <span className="absolute right-[17px] top-3 text-[13px] text-[#999] tabular-nums">{ddayLabel(dday)}</span>
      {wide ? (
        <span className="flex h-8 items-center pr-14">
          <CompanyMark name={name} logo={logo} size={32} wide />
        </span>
      ) : (
        <CompanyMark name={name} logo={logo} size={32} />
      )}
      <span className="mt-[6px] block text-base font-medium leading-6 tracking-[-0.16px] text-[#272727] truncate">{name}</span>
      <span className="mt-px line-clamp-2 text-[13px] leading-[19px] tracking-[-0.13px] text-[#474747]">{shortTitle(title)}</span>
    </button>
  )
}
