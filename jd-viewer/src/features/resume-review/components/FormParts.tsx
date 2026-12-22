import { useLayoutEffect, useRef, type ClipboardEvent, type KeyboardEvent, type ReactNode, type TextareaHTMLAttributes } from 'react'
import { tidyPeriod } from '../utils/resumeBlocks'
import { alertText, field, hintText, labelText, miniBtn } from './styles'

/**
 * 입력 폼(시안 A)의 작은 부품 — 라벨 붙은 칸, 기간, 한 줄씩 적는 목록, 칩, 블록 틀.
 * 모든 입력에 라벨이 있고(눈에 보이거나 aria-label), 오류는 칸 바로 밑에 원인 + 고치는 법으로 붙는다(UX-19).
 */

export type Errs = Record<string, string>

export function ErrorLine({ id, text }: { id: string; text?: string }) {
  if (!text) return null
  return (
    <p id={`${id}-err`} className={`mt-1 ${alertText}`}>
      {text}
    </p>
  )
}

const describedBy = (id: string, errs: Errs, extra?: string) => [errs[id] ? `${id}-err` : '', extra ?? ''].filter(Boolean).join(' ') || undefined

/** 라벨 + 칸 + 오류. 필수는 별표가 아니라 '필수'라는 글자로(UX-15). */
export function TextField({
  id,
  label,
  value,
  onChange,
  errs,
  required,
  optional,
  placeholder,
  type = 'text',
  autoComplete,
  inputMode,
  maxLength = 200,
  className = '',
  onBlur,
}: {
  id: string
  label: string
  value: string
  onChange: (v: string) => void
  errs: Errs
  required?: boolean
  optional?: boolean
  placeholder?: string
  type?: 'text' | 'tel' | 'email' | 'url'
  autoComplete?: string
  inputMode?: 'text' | 'numeric' | 'decimal' | 'tel' | 'email' | 'url'
  maxLength?: number
  className?: string
  onBlur?: () => void
}) {
  return (
    <div className={className}>
      <label htmlFor={id} className={labelText}>
        {label}
        {required && <span className="ml-1.5 text-[#c0392b]">필수</span>}
        {optional && <span className="ml-1.5 font-normal text-(--color-muted)">선택</span>}
      </label>
      <input
        id={id}
        type={type}
        className={`${field} h-11 sm:h-9`}
        value={value}
        placeholder={placeholder}
        autoComplete={autoComplete ?? 'off'}
        inputMode={inputMode}
        maxLength={maxLength}
        onChange={(e) => onChange(e.target.value)}
        onBlur={onBlur}
        aria-invalid={errs[id] ? true : undefined}
        aria-describedby={describedBy(id, errs)}
      />
      <ErrorLine id={id} text={errs[id]} />
    </div>
  )
}

/** 기간 — 시작 · 끝(YYYY.MM) + '재직 중/진행 중'. 칸을 떠날 때 '202403'·'2024.3' 을 '2024.03' 으로 고쳐 준다. */
export function PeriodField({
  idBase,
  from,
  to,
  current,
  nowLabel,
  onChange,
  errs,
  required,
  label = '기간',
}: {
  idBase: string
  from: string
  to: string
  current?: boolean
  /** 없으면 '…중' 체크를 그리지 않는다(학력). */
  nowLabel?: string
  onChange: (p: { from?: string; to?: string; current?: boolean }) => void
  errs: Errs
  required?: boolean
  label?: string
}) {
  const fromId = `${idBase}-from`
  const toId = `${idBase}-to`
  const nowId = `${idBase}-now`
  const input = `${field.replace('w-full ', '')} mt-0 h-11 w-[8.25rem] tabular-nums sm:h-9 sm:w-24`
  return (
    <fieldset className="min-w-0">
      <legend className={labelText}>
        {label}
        {required && <span className="ml-1.5 text-[#c0392b]">필수</span>}
      </legend>
      <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-2">
        <input
          id={fromId}
          className={input}
          value={from}
          placeholder="YYYY.MM"
          inputMode="decimal"
          maxLength={10}
          aria-label={`${label} 시작 연월`}
          onChange={(e) => onChange({ from: e.target.value })}
          onBlur={() => from !== tidyPeriod(from) && onChange({ from: tidyPeriod(from) })}
          aria-invalid={errs[fromId] ? true : undefined}
          aria-describedby={describedBy(fromId, errs)}
        />
        <span aria-hidden className="text-(--color-muted)">
          ~
        </span>
        <input
          id={toId}
          className={`${input} disabled:bg-[#f1f3f5] disabled:text-[#767676]`}
          value={current ? '' : to}
          placeholder={current ? nowLabel : 'YYYY.MM'}
          inputMode="decimal"
          maxLength={10}
          disabled={current}
          aria-label={`${label} 끝 연월`}
          onChange={(e) => onChange({ to: e.target.value })}
          onBlur={() => to !== tidyPeriod(to) && onChange({ to: tidyPeriod(to) })}
          aria-invalid={errs[toId] ? true : undefined}
          aria-describedby={describedBy(toId, errs)}
        />
        {nowLabel && (
          <label htmlFor={nowId} className="inline-flex h-11 items-center gap-2 text-sm text-(--color-text) sm:h-9">
            <input id={nowId} type="checkbox" className="size-5 accent-(--color-navy) sm:size-4" checked={!!current} onChange={(e) => onChange({ current: e.target.checked })} />
            {nowLabel}
          </label>
        )}
      </div>
      <ErrorLine id={fromId} text={errs[fromId]} />
      <ErrorLine id={toId} text={errs[toId]} />
    </fieldset>
  )
}

/** 높이가 글에 맞춰 늘어나는 한 줄 칸(폰에서 긴 문장이 접혀 보이게). */
function AutoArea(props: TextareaHTMLAttributes<HTMLTextAreaElement> & { value: string }) {
  const ref = useRef<HTMLTextAreaElement>(null)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${el.scrollHeight + 2}px`
  }, [props.value])
  return <textarea ref={ref} rows={1} {...props} />
}

const BULLET_MARK = /^\s*(?:[-•·*▪◦–—]|\d{1,2}[.)])\s+/

/**
 * '한 일과 결과' — 한 줄에 한 칸(= 글에서 `- ` 한 줄 = AI 점검이 인용하는 한 줄).
 * Enter = 다음 줄, 빈 줄에서 Backspace = 그 줄 빼기, 여러 줄을 붙여 넣으면 여러 칸으로 나뉜다.
 */
export function BulletList({
  idBase,
  label,
  lines,
  onChange,
  focus,
  hint,
}: {
  idBase: string
  label: string
  lines: string[]
  onChange: (lines: string[]) => void
  focus: (id: string, caret?: 'end') => void
  hint?: ReactNode
}) {
  const lineId = (i: number) => `${idBase}-line-${i}`
  const set = (i: number, v: string) => onChange(lines.map((l, j) => (j === i ? v : l)))
  const insert = (at: number, add: string[]) => {
    onChange([...lines.slice(0, at), ...add, ...lines.slice(at)])
    focus(lineId(at + add.length - 1), 'end')
  }
  const remove = (i: number) => {
    const next = lines.filter((_, j) => j !== i)
    onChange(next.length ? next : [''])
    focus(next.length ? lineId(Math.max(0, i - 1)) : lineId(0), 'end')
  }
  const onKey = (i: number) => (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.nativeEvent.isComposing) return
    const el = e.currentTarget
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      const head = el.value.slice(0, el.selectionStart)
      const tail = el.value.slice(el.selectionEnd)
      const next = [...lines]
      next[i] = head
      next.splice(i + 1, 0, tail)
      onChange(next)
      focus(lineId(i + 1))
    } else if (e.key === 'Backspace' && el.value === '' && lines.length > 1) {
      e.preventDefault()
      remove(i)
    }
  }
  const onPaste = (i: number) => (e: ClipboardEvent<HTMLTextAreaElement>) => {
    const text = e.clipboardData.getData('text')
    if (!text.includes('\n')) return
    e.preventDefault()
    const parts = text
      .split(/\r?\n/)
      .map((l) => l.replace(BULLET_MARK, '').trim())
      .filter(Boolean)
    if (!parts.length) return
    const el = e.currentTarget
    const first = el.value.slice(0, el.selectionStart) + parts[0]
    const next = [...lines]
    next[i] = first
    next.splice(i + 1, 0, ...parts.slice(1))
    onChange(next)
    focus(lineId(i + parts.length - 1), 'end')
  }
  return (
    <fieldset className="min-w-0">
      <legend className={labelText}>
        {label} <span className="font-normal text-(--color-muted)">· 한 줄에 하나</span>
      </legend>
      <ol className="mt-1 space-y-2">
        {lines.map((l, i) => (
          <li key={i} className="flex items-start gap-1">
            <span aria-hidden className="w-4 shrink-0 pt-3 text-center text-(--color-muted) sm:pt-2">
              –
            </span>
            <AutoArea
              id={lineId(i)}
              className={`${field} mt-0 min-h-11 resize-none py-2.5 leading-6 sm:min-h-9 sm:py-1.5`}
              value={l}
              maxLength={300}
              aria-label={`${label} ${i + 1}번째 줄`}
              onChange={(e) => set(i, e.target.value.replace(/\n/g, ' '))}
              onKeyDown={onKey(i)}
              onPaste={onPaste(i)}
            />
            <button type="button" className={`${miniBtn} shrink-0 no-underline`} aria-label={`${label} ${i + 1}번째 줄 빼기`} onClick={() => remove(i)}>
              <span aria-hidden className="text-lg leading-none text-[#474747]">
                ×
              </span>
            </button>
          </li>
        ))}
      </ol>
      <button type="button" className={`${miniBtn} mt-1 px-0 font-medium text-(--color-navy)`} onClick={() => insert(lines.length, [''])}>
        + 줄 추가
      </button>
      {hint && <div className={`mt-1 space-y-0.5 ${hintText}`}>{hint}</div>}
    </fieldset>
  )
}

/** 칩 — Enter·쉼표로 넣고, 빈 칸에서 Backspace 로 마지막을 뺀다. 빼기 단추는 'Java 빼기'. */
export function ChipInput({ id, label, items, onChange, placeholder = '입력 후 Enter', hideLabel }: { id: string; label: string; items: string[]; onChange: (items: string[]) => void; placeholder?: string; hideLabel?: boolean }) {
  const inputRef = useRef<HTMLInputElement>(null)
  const add = (raw: string) => {
    const got = raw
      .split(/[,\n]/)
      .map((x) => x.trim())
      .filter(Boolean)
      .filter((x) => !items.includes(x))
    if (got.length) onChange([...items, ...got].slice(0, 40))
  }
  return (
    <div className="min-w-0">
      <label htmlFor={id} className={hideLabel ? 'sr-only' : labelText}>
        {label}
      </label>
      <div className={`${field} flex min-h-11 flex-wrap items-center gap-1.5 py-1.5 sm:min-h-9 sm:py-1`} onClick={() => inputRef.current?.focus()}>
        {items.map((x) => (
          <span key={x} className="inline-flex items-center gap-1 rounded-full border border-[#8f8f8f] bg-white py-0.5 pr-0.5 pl-2.5 text-sm">
            {x}
            <button
              type="button"
              className="inline-flex size-8 items-center justify-center rounded-full text-[#474747] hover:bg-[#f1f3f5] sm:size-6"
              aria-label={`${x} 빼기`}
              onClick={(e) => {
                e.stopPropagation()
                onChange(items.filter((y) => y !== x))
                inputRef.current?.focus()
              }}
            >
              <span aria-hidden>×</span>
            </button>
          </span>
        ))}
        <input
          ref={inputRef}
          id={id}
          className="h-9 min-w-[8rem] flex-1 bg-transparent text-base outline-none placeholder:text-[#767676] sm:h-7 sm:text-sm"
          placeholder={placeholder}
          maxLength={60}
          onKeyDown={(e) => {
            if (e.nativeEvent.isComposing) return
            const v = e.currentTarget.value
            if (e.key === 'Enter' || e.key === ',') {
              e.preventDefault()
              add(v)
              e.currentTarget.value = ''
            } else if (e.key === 'Backspace' && v === '' && items.length) {
              e.preventDefault()
              onChange(items.slice(0, -1))
            }
          }}
          onBlur={(e) => {
            if (e.currentTarget.value.trim()) {
              add(e.currentTarget.value)
              e.currentTarget.value = ''
            }
          }}
          onPaste={(e) => {
            const t = e.clipboardData.getData('text')
            if (!/[,\n]/.test(t)) return
            e.preventDefault()
            add(t)
          }}
        />
      </div>
    </div>
  )
}

/**
 * 블록 틀(회사 1 · 프로젝트 1) — fieldset + legend, 위로·아래로·삭제(끌기 없이 단추로, 2.5.7), 접힌 요약.
 */
export function BlockShell({
  id,
  legend,
  index,
  count,
  open,
  summary,
  onToggle,
  onMove,
  onRemove,
  children,
}: {
  id: string
  legend: string
  index: number
  count: number
  open: boolean
  summary: { head: string; sub: string }
  onToggle: () => void
  onMove: (dir: -1 | 1) => void
  onRemove: () => void
  children: ReactNode
}) {
  if (!open)
    return (
      <div id={id} className="flex items-center justify-between gap-3 rounded-lg border border-[#8f8f8f] px-4 py-2">
        <div className="min-w-0">
          <p className="truncate text-sm font-medium text-(--color-text)">{summary.head || `${legend} (비어 있음)`}</p>
          {summary.sub && <p className="truncate text-[13px] text-(--color-muted)">{summary.sub}</p>}
        </div>
        <button type="button" id={`${id}-toggle`} className={`${miniBtn} shrink-0`} aria-expanded={false} aria-label={`${legend} 펼치기`} onClick={onToggle}>
          펼치기 <span aria-hidden>▾</span>
        </button>
      </div>
    )
  return (
    <fieldset id={id} className="min-w-0 space-y-4 rounded-lg border border-[#8f8f8f] px-4 pt-2 pb-4">
      <legend className="sr-only">{legend}</legend>
      <div className="flex flex-wrap items-center justify-between gap-x-2">
        <p aria-hidden className="text-[13px] font-medium text-[#474747]">
          {legend}
        </p>
        <div className="flex items-center">
          {count > 1 && (
            <>
              <button type="button" id={`${id}-up`} className={miniBtn} disabled={index === 0} aria-label={`${legend} 위로`} onClick={() => onMove(-1)}>
                <span aria-hidden>↑ </span>위로
              </button>
              <button type="button" id={`${id}-down`} className={miniBtn} disabled={index === count - 1} aria-label={`${legend} 아래로`} onClick={() => onMove(1)}>
                <span aria-hidden>↓ </span>아래로
              </button>
              <button type="button" className={miniBtn} aria-expanded aria-label={`${legend} 접기`} onClick={onToggle}>
                접기
              </button>
            </>
          )}
          <button type="button" className={miniBtn} aria-label={`${legend} 삭제`} onClick={onRemove}>
            삭제
          </button>
        </div>
      </div>
      {children}
    </fieldset>
  )
}
