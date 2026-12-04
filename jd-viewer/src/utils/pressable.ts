import type { KeyboardEvent } from 'react'

/**
 * 단추가 아닌 칸(<tr>·<div>·<g>)을 누르는 자리의 키보드 길 — Tab 으로 닿고 Enter·Space 로 누른다.
 * 표의 줄(<tr>)·안에 단추가 든 칸은 역할을 지키려고 role 을 바꾸지 않는다(`row: true`). 그 밖은 role="button".
 * 새로 만드는 자리는 진짜 <button> 을 쓴다 — 이건 이미 있는 칸을 고치는 용도다.
 */
export function pressable(fn: () => void, opts: { row?: boolean } = {}) {
  return {
    ...(opts.row ? {} : { role: 'button' as const }),
    tabIndex: 0,
    onKeyDown: (e: KeyboardEvent) => {
      if (e.target !== e.currentTarget) return
      if (e.key !== 'Enter' && e.key !== ' ') return
      e.preventDefault()
      fn()
    },
  }
}
