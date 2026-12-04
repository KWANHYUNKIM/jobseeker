import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'

/**
 * 메인 화면의 탭 한 줄 — 트렌드 Pick 직무 탭(원본)·회사 유형별 칩·하는 일·유형 목록이 같이 쓴다.
 * 모양은 셋이다:
 *   chip — 30px 알약(트렌드 Pick 그대로). 한 줄만, 넘치면 옆으로 밀고 오른쪽(밀었으면 왼쪽도) 끝을 흐린다.
 *   text — 밑줄 글자 탭(하는 일). 칩보다 한 단계 조용하다.
 *   list — 세로 목록(회사 유형별 데스크톱 시안 B). 줄 44px, 고르면 왼쪽 코럴 막대.
 * 접근성은 APG 탭: 고른 탭만 Tab 으로 들어오고(roving tabIndex) ←/→(list 는 ↑/↓)·Home/End 로 옮기며 바로 고른다.
 */
export interface ChipItem {
  key: string
  label: string
  /** 칩 뒤의 작은 숫자·말(#666) */
  count?: ReactNode
}

/** 탭 버튼 id — 패널의 aria-labelledby 가 `${idBase}-tab-${key}` 로 가리킨다 */
function tabId(idBase: string, key: string) {
  return `${idBase}-tab-${key}`
}

export function ChipStrip({
  items,
  value,
  onChange,
  label,
  idBase,
  controls,
  variant = 'chip',
  className = '',
}: {
  items: ChipItem[]
  value: string
  onChange: (key: string) => void
  /** tablist 의 이름(화면 읽기) */
  label: string
  idBase: string
  /** 탭이 바꾸는 패널의 id */
  controls?: string
  variant?: 'chip' | 'text' | 'list'
  className?: string
}) {
  const scroller = useRef<HTMLDivElement>(null)
  const [fade, setFade] = useState({ left: false, right: false })
  const vertical = variant === 'list'

  const measure = () => {
    const el = scroller.current
    if (!el || vertical) return
    const left = el.scrollLeft > 1
    const right = el.scrollLeft + el.clientWidth < el.scrollWidth - 1
    setFade((f) => (f.left === left && f.right === right ? f : { left, right }))
  }

  // 고른 칩이 줄 밖에 있으면 줄만 옆으로 민다(scrollIntoView 는 화면 전체를 세로로도 움직여서 쓰지 않는다)
  useLayoutEffect(() => {
    const el = scroller.current
    if (!el || vertical) return
    const on = el.querySelector<HTMLElement>('[aria-selected="true"]')
    if (on) {
      const l = on.offsetLeft - el.offsetLeft
      if (l < el.scrollLeft) el.scrollLeft = l - 16
      else if (l + on.offsetWidth > el.scrollLeft + el.clientWidth) el.scrollLeft = l + on.offsetWidth - el.clientWidth + 24
    }
    measure()
  })
  useEffect(() => {
    if (vertical) return
    window.addEventListener('resize', measure)
    return () => window.removeEventListener('resize', measure)
  })

  const onKey = (e: KeyboardEvent<HTMLButtonElement>, i: number) => {
    const prev = vertical ? 'ArrowUp' : 'ArrowLeft'
    const next = vertical ? 'ArrowDown' : 'ArrowRight'
    let j = -1
    if (e.key === next) j = (i + 1) % items.length
    else if (e.key === prev) j = (i - 1 + items.length) % items.length
    else if (e.key === 'Home') j = 0
    else if (e.key === 'End') j = items.length - 1
    if (j < 0) return
    e.preventDefault()
    onChange(items[j].key)
    requestAnimationFrame(() => document.getElementById(tabId(idBase, items[j].key))?.focus())
  }

  const cls = (on: boolean) => {
    if (variant === 'list')
      return (
        'relative flex w-full items-center justify-between h-[44px] pl-4 pr-3 border-b border-[#eeeeee] text-left text-[15px] leading-[22px] tracking-[-0.3px] text-[#272727] ' +
        // 안 고른 줄은 목록 줄 조리법(띠 + 자라는 막대). 고른 줄은 제 코랄 막대(before:)를 그대로 쓴다
        (on ? 'font-bold before:absolute before:inset-y-0 before:left-0 before:w-[2px] before:bg-(--color-accent)' : 'ix-row font-normal')
      )
    if (variant === 'text')
      return (
        'relative shrink-0 snap-start h-[28px] text-[13px] leading-[19px] tracking-[-0.3px] ' +
        (on
          ? 'font-medium text-[#272727] after:absolute after:inset-x-0 after:bottom-0 after:h-[2px] after:bg-(--color-accent)'
          : 'text-[#666] hover:text-text')
      )
    return (
      'ix-chip shrink-0 snap-start h-[30px] px-[15px] rounded-[15px] border bg-white text-[13px] leading-[19px] tracking-[-0.3px] ' +
      (on ? 'border-(--color-accent) text-(--color-accent)' : 'border-[#d8d8d8] text-[#272727]')
    )
  }

  return (
    <div className={`relative min-w-0 ${className}`}>
      <div
        ref={scroller}
        role="tablist"
        aria-label={label}
        aria-orientation={vertical ? 'vertical' : 'horizontal'}
        onScroll={measure}
        className={
          vertical
            ? 'flex flex-col'
            : `flex items-center overflow-x-auto no-scrollbar snap-x ${variant === 'text' ? 'gap-4' : 'gap-2'}`
        }
      >
        {items.map((x, i) => {
          const on = x.key === value
          return (
            <button
              key={x.key}
              id={tabId(idBase, x.key)}
              type="button"
              role="tab"
              aria-selected={on}
              aria-controls={controls}
              tabIndex={on ? 0 : -1}
              onClick={() => onChange(x.key)}
              onKeyDown={(e) => onKey(e, i)}
              className={cls(on)}
            >
              {x.label}
              {x.count != null &&
                (variant === 'list' ? (
                  <span className="text-sm font-normal tabular-nums text-[#666]">{x.count}</span>
                ) : (
                  <span className="ml-[5px] text-xs tabular-nums text-[#666]">{x.count}</span>
                ))}
            </button>
          )
        })}
      </div>
      {!vertical && fade.left && <span aria-hidden className="pointer-events-none absolute inset-y-0 left-0 w-6 bg-linear-to-r from-white to-transparent" />}
      {!vertical && fade.right && <span aria-hidden className="pointer-events-none absolute inset-y-0 right-0 w-6 bg-linear-to-l from-white to-transparent" />}
    </div>
  )
}
