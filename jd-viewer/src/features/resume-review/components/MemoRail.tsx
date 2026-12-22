import { MEMO_COLOR, type Memo, type MemoType } from '../utils/memos'
import { SECTION_LABEL } from '../utils/sections'

export type MemoAction = 'done' | 'skip' | 'apply'

const GROUPS: [MemoType, string, string][] = [
  ['fix', '보완 필요', '내가 한 일·근거'],
  ['add', '추가 내용 필요', '공고가 요구하는데 이력서에 없음'],
  ['good', '잘된 점', '그대로 두세요'],
]

export function MemoBadge({ m, size = 18 }: { m: Memo; size?: number }) {
  return (
    <span
      aria-hidden
      style={{ width: size, height: size }}
      className={`inline-grid flex-none place-items-center rounded-full text-[10.5px] font-bold ${MEMO_COLOR[m.type].badge}`}
    >
      {m.n ?? '✓'}
    </span>
  )
}

const btn = 'inline-flex h-9 items-center rounded-[18px] px-3 text-[12.5px] font-medium sm:h-7 sm:rounded-[14px]'
const btnFill = `${btn} bg-(--color-navy) text-white disabled:opacity-50`
const btnLine = `${btn} border border-[#d8d8d8] bg-white text-[#666] disabled:opacity-50`

/** 메모 한 장 — 입력칸 없이 말과 버튼 두 개만. 넓은 화면은 오른쪽 목록, 좁은 화면은 그 문장 바로 아래. */
export function MemoCard({ m, on, busy, readOnly, onSelect, onAction }: {
  m: Memo
  on: boolean
  busy: boolean
  readOnly: boolean
  onSelect: () => void
  onAction: (a: MemoAction) => void
}) {
  const kind = m.item?.kind
  const primary = kind === 'rewrite' ? '제안대로 바꾸기' : kind === 'remove' ? '빼기' : '고쳤어요 ✓'
  return (
    <div
      id={`memo-${m.key}`}
      onClick={onSelect}
      className={`scroll-mt-24 rounded-[10px] border bg-white px-3.5 py-3 text-[13px] leading-relaxed text-(--color-text) ${on ? 'border-(--color-navy) shadow-[0_2px_10px_rgba(60,55,122,0.12)]' : 'border-(--color-border)'}`}
    >
      <div className="flex items-center gap-2">
        <MemoBadge m={m} />
        <b className="min-w-0 flex-1 text-[13.5px]">{m.title}</b>
        <span className="text-[11.5px] text-[#999]">{SECTION_LABEL[m.section]}</span>
      </div>
      {m.quote && m.type !== 'good' && (
        <p className="mt-1.5 line-clamp-2 border-l-2 border-(--color-border) pl-2 text-xs text-[#888]">{m.quote}</p>
      )}
      <p className="mt-1">{m.body}</p>
      {kind === 'rewrite' && m.item && (
        <p className="mt-1.5 rounded-md bg-(--color-band) px-2.5 py-1.5 text-[13px] text-(--color-text)">{m.item.suggestion}</p>
      )}
      {m.why && <p className="mt-1 text-xs font-bold text-[#0f7b4a]">{m.why}</p>}
      {m.type !== 'good' && !readOnly && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          <button type="button" disabled={busy} onClick={(e) => { e.stopPropagation(); onAction(kind === 'rewrite' || kind === 'remove' ? 'apply' : 'done') }} className={btnFill}>
            {primary}
          </button>
          <button type="button" disabled={busy} onClick={(e) => { e.stopPropagation(); onAction('skip') }} className={btnLine}>
            이번엔 넘기기
          </button>
        </div>
      )}
    </div>
  )
}

/** 오른쪽 — 검토 메모를 종류별로(보완 필요 · 추가 내용 필요 · 잘된 점). */
export function MemoRail({ memos, selected, busyKey, readOnly, onSelect, onAction }: {
  memos: Memo[]
  selected: string | null
  busyKey: string | null
  readOnly: boolean
  onSelect: (key: string) => void
  onAction: (m: Memo, a: MemoAction) => void
}) {
  if (!memos.length) return <p className="break-keep text-sm text-(--color-muted)">지금 붙일 검토 메모가 없어요. 이력서를 고치고 저장하면 다시 살펴봐요.</p>
  return (
    <div className="space-y-5">
      {GROUPS.map(([type, label, sub]) => {
        const list = memos.filter((m) => m.type === type)
        if (!list.length) return null
        return (
          <section key={type} aria-label={label}>
            <div className="mb-2 flex items-baseline gap-1.5 text-[13.5px]">
              <i className={`h-2 w-2 self-center rounded-full ${MEMO_COLOR[type].dot}`} />
              <b className="text-(--color-text)">{label}</b>
              <span className="text-(--color-muted)">{list.length}</span>
              <span className="ml-auto text-[11.5px] text-[#999]">{sub}</span>
            </div>
            <div className="space-y-2">
              {list.map((m) => (
                <MemoCard key={m.key} m={m} on={selected === m.key} busy={busyKey === m.key} readOnly={readOnly} onSelect={() => onSelect(m.key)} onAction={(a) => onAction(m, a)} />
              ))}
            </div>
          </section>
        )
      })}
    </div>
  )
}
