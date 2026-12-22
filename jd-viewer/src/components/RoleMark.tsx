/**
 * 직무 풀이 표시 — 직무 역설계(engine/roles)가 공고 줄마다 "쉽게 말하면·왜 필요한가"를 붙여 둔 공고.
 * IT_Company 회의 role-reading-badge R3 · B '형광펜'(대표 선택): 상자 없이 비스듬한 노란 형광펜 자국 위에 먹색 "풀이".
 * "이미 형광펜으로 줄마다 표시해 둔 공고"라는 뜻이다.
 *
 * - 대비는 먹색 글자가 진다(#272727 / #ffd84d 10.8:1). 노랑만으로는 흰 바탕 경계 1.24:1 이라 글자를 절대 빼지 않는다.
 * - 노랑은 색상각 45° 이상으로 둔다 — 주황 쪽으로 가면 '주의'로 읽힌다.
 * - 뜻은 색만으로 말하지 않는다 — '풀이' 글자 + 기울어진 형광펜 모양(페이지의 어떤 알약과도 다르다).
 *   표시는 aria-hidden, 읽는 글은 링크 안의 RoleMarkSr 가 맡는다.
 * - 풀이가 없는 줄은 아무것도 그리지 않는다(자리 비움 없음).
 *
 * size: row = 잡 리스트 데스크톱(약 40×28), mini = 휴대폰·메인 카드·순위 줄(약 28×20). 위치는 부모가 className 으로 정한다.
 */
export function RoleMark({ size = 'row', className = '' }: { size?: 'row' | 'mini'; className?: string }) {
  const big = size === 'row'
  return (
    <span
      aria-hidden
      className={
        'pointer-events-none relative inline-flex shrink-0 items-center justify-center font-bold text-[#272727] ' +
        (big ? 'w-10 h-7 text-[15px] tracking-[-0.3px]' : 'w-7 h-5 text-[11.5px] tracking-[-0.2px]') +
        ' ' +
        className
      }
    >
      {/* 형광펜 자국 — 글자 아래쪽을 비스듬히 칠한다 */}
      <span
        className={'absolute -skew-x-12 -rotate-2 bg-[#ffd84d] ' + (big ? 'inset-x-0.5 top-[10px] bottom-[3px]' : 'inset-x-px top-[7px] bottom-[2px]')}
      />
      <span className="relative">풀이</span>
    </span>
  )
}

/** 화면 읽기 프로그램용 — 공고 링크 안에 넣는다(표시는 aria-hidden). */
export function RoleMarkSr() {
  return <span className="sr-only">, 직무 풀이 있음</span>
}
