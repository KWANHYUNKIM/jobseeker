import { useLayoutEffect, useRef, type ReactNode } from 'react'
import { firstBlockEnd, isHeadLine, MEMO_COLOR, type Memo } from '../utils/memos'
import { SECTION_KEYS, SECTION_LABEL, type SectionKey, type Sections } from '../utils/sections'
import { MemoBadge } from './MemoRail'

/**
 * 왼쪽 — 이력서를 문서 그대로(노션처럼). 고칠 줄은 색과 번호, 공고가 요구하는 내용은 칸 안 콜아웃.
 * 칸을 누르면 그 자리가 바로 고칠 수 있는 글이 된다(입력 폼으로 넘어가지 않는다). 칠한 글을 누르면 그 메모가 열린다.
 * 좁은 화면은 renderCard 로 메모를 그 줄 바로 아래에 편다.
 */
export function ReviewDoc({ sections, memos, selected, editing, readOnly, onSelect, onEdit, onChange, renderCard }: {
  sections: Sections
  memos: Memo[]
  selected: string | null
  editing: SectionKey | null
  readOnly: boolean
  onSelect: (key: string) => void
  onEdit: (k: SectionKey | null) => void
  onChange: (k: SectionKey, text: string) => void
  renderCard?: (m: Memo) => ReactNode
}) {
  return (
    <div className="min-w-0 text-[15px] leading-[1.85] text-(--color-text) [overflow-wrap:anywhere]">
      {SECTION_KEYS.map((k) => (
        <section key={k} aria-labelledby={`rd-${k}`} className="pt-6 first:pt-0">
          <h3 id={`rd-${k}`} className="mb-1.5 flex items-center gap-2 text-[13px] font-bold tracking-[0.5px] text-[#999]">
            {SECTION_LABEL[k]}
            {!readOnly && editing !== k && <span className="text-[11.5px] font-normal tracking-normal text-[#bbb]">누르면 바로 고쳐요</span>}
          </h3>
          {editing === k ? (
            <SectionEditor text={sections[k]} onChange={(t) => onChange(k, t)} onDone={() => onEdit(null)} />
          ) : (
            <SectionView
              k={k}
              text={sections[k]}
              memos={memos.filter((m) => m.section === k)}
              selected={selected}
              onSelect={onSelect}
              onEdit={readOnly ? undefined : () => onEdit(k)}
              renderCard={renderCard}
            />
          )}
        </section>
      ))}
    </div>
  )
}

function SectionView({ k, text, memos, selected, onSelect, onEdit, renderCard }: {
  k: SectionKey
  text: string
  memos: Memo[]
  selected: string | null
  onSelect: (key: string) => void
  onEdit?: () => void
  renderCard?: (m: Memo) => ReactNode
}) {
  const lines = text.split('\n')
  const cut = memos.some((m) => m.at === 'first-block') ? firstBlockEnd(text) : -1
  const callout = (m: Memo) => (
    <div key={m.key} onClick={(e) => { e.stopPropagation(); onSelect(m.key) }}
      className={`my-2.5 flex cursor-pointer gap-2.5 rounded-lg border-l-[3px] border-[#2f6fd6] bg-[#eef5ff] px-3.5 py-2.5 text-[13.5px] leading-relaxed ${selected === m.key ? 'ring-2 ring-(--color-navy)/30' : ''}`}>
      <MemoBadge m={m} size={20} />
      <div className="min-w-0">
        <b>{m.title}</b>
        <p className="text-[#333]">{m.body}</p>
        {m.why && <p className="text-[12.5px] font-bold text-[#0f7b4a]">{m.why}</p>}
      </div>
    </div>
  )
  const out: ReactNode[] = []
  let list: ReactNode[] = []
  const flush = () => {
    if (list.length) out.push(<ul key={`ul${out.length}`} className="list-disc pl-5">{list}</ul>)
    list = []
  }
  let at = 0
  lines.forEach((raw, i) => {
    if (cut >= 0 && at === cut) {
      flush()
      memos.filter((m) => m.at === 'first-block').forEach((m) => out.push(callout(m)))
    }
    at += raw.length + 1
    const bullet = /^\s*-\s+/.test(raw)
    const line = raw.replace(/^\s*-\s+/, '')
    const hits = memos.filter((m) => m.quote && line.includes(m.quote.replace(/^\s*-\s+/, '')))
    const body = mark(line, hits, selected, onSelect)
    const under = renderCard ? hits.filter((m) => m.type !== 'good').map((m) => <div key={m.key} className="my-2">{renderCard(m)}</div>) : []
    if (bullet) list.push(<li key={i} className="my-0.5">{body}{under}</li>)
    else {
      flush()
      if (!line.trim()) out.push(<div key={i} className="h-2" />)
      else out.push(<p key={i} className={isHeadLine(k, raw) ? 'mt-2.5 font-bold' : 'my-0.5'}>{body}</p>)
      out.push(...under)
    }
  })
  flush()
  if (cut >= text.length) memos.filter((m) => m.at === 'first-block').forEach((m) => out.push(callout(m)))
  memos.filter((m) => m.at === 'end').forEach((m) => out.push(callout(m)))
  return (
    <div
      role={onEdit ? 'button' : undefined}
      tabIndex={onEdit ? 0 : undefined}
      onClick={onEdit}
      onKeyDown={onEdit ? (e) => { if (e.key === 'Enter') onEdit() } : undefined}
      className={`rounded-md ${onEdit ? '-mx-2 cursor-text px-2 py-1 hover:bg-[#fafafa] focus-visible:outline-2 focus-visible:outline-(--color-navy)' : ''}`}
    >
      {text.trim() ? out : <p className="text-[#999]">비어 있어요{onEdit ? ' — 눌러서 적어요' : ''}</p>}
    </div>
  )
}

/** 줄 안의 칠할 글에 색과 번호를 단다. 칠한 글을 누르면 그 메모가 열린다(칸 고치기로 넘어가지 않는다). */
function mark(line: string, hits: Memo[], selected: string | null, onSelect: (key: string) => void): ReactNode {
  if (!hits.length) return line
  const m = hits[0]
  const q = m.quote!.replace(/^\s*-\s+/, '')
  const i = line.indexOf(q)
  return (
    <>
      {line.slice(0, i)}
      <mark
        onClick={(e) => { e.stopPropagation(); onSelect(m.key) }}
        className={`cursor-pointer rounded-[3px] bg-transparent px-0.5 text-inherit ${MEMO_COLOR[m.type].mark} ${selected === m.key ? 'outline-2 outline-(--color-navy)/40' : ''}`}
      >
        {q}
        <span className="ml-0.5 inline-block align-[3px]"><MemoBadge m={m} size={17} /></span>
      </mark>
      {line.slice(i + q.length)}
    </>
  )
}

/** 칸 하나를 그 자리에서 고친다 — 테두리 없는 글상자가 글 길이만큼 늘어난다. Esc 나 바깥을 누르면 문서로 돌아간다. */
function SectionEditor({ text, onChange, onDone }: { text: string; onChange: (t: string) => void; onDone: () => void }) {
  const ref = useRef<HTMLTextAreaElement>(null)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${el.scrollHeight + 2}px`
  }, [text])
  useLayoutEffect(() => {
    ref.current?.focus()
  }, [])
  return (
    <div className="-mx-2 rounded-md bg-[#fafafa] px-2 py-1 ring-2 ring-(--color-navy)/25">
      <textarea
        ref={ref}
        value={text}
        onChange={(e) => onChange(e.target.value)}
        onBlur={onDone}
        onKeyDown={(e) => { if (e.key === 'Escape') onDone() }}
        aria-label="이 칸 고치기"
        className="block w-full resize-none bg-transparent text-base leading-[1.85] text-(--color-text) outline-none sm:text-[15px]"
      />
      <p className="pb-1 text-[11.5px] text-[#999]">줄 앞에 ‘- ’를 쓰면 목록이 돼요 · 다 고쳤으면 바깥을 누르세요</p>
    </div>
  )
}
