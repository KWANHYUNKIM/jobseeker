import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { isHeadLine } from '../utils/memos'
import { pastedSections, TAG_LABEL, type PasteLine, type Tag } from '../utils/pasteSplit'
import { charCount, SECTION_KEYS, SECTION_LABEL } from '../utils/sections'
import type { ReadFile } from '../utils/fileRead'
import { mutedLink, pillFill, pillLine } from './styles'

const MOVE_TO: Tag[] = [...SECTION_KEYS, 'contact']
const UNDECIDED_INLINE = 5

/** '로'/'으로' — 받침이 없거나 ㄹ 받침이면 '로'(소개로·기술로), 그 밖의 받침이면 '으로'(경력으로). */
function euro(word: string): string {
  const c = word.charCodeAt(word.length - 1) - 0xac00
  if (c < 0 || c > 11171) return '로'
  const jong = c % 28
  return jong === 0 || jong === 8 ? '로' : '으로'
}
const BULLET = /^\s*(?:[-•·*▪◦–—>‣○●■□※]|\d{1,2}[.)])\s+/

/**
 * 시안 v10 ③ — 가져온 글(파일·붙여넣기)을 줄 고르기 화면 없이 바로 노션식 문서로 보여 준다.
 * 줄의 칸은 글자 규칙(pasteSplit.tagLines)이 정하고, 틀린 줄만 왼쪽 ⋮⋮ 로 다른 칸에 옮기거나 뺀다. 글자는 그 줄을 눌러 바로 고친다.
 * '이대로 저장' 전에는 아무것도 저장하지 않는다(원문은 이 컴포넌트의 메모리에만 있다).
 */
export function ImportDoc({ lines, onLines, source, title, onTitle, busy, replacing, onSave, onFill, onAgain, onCancel }: {
  lines: PasteLine[]
  onLines: (lines: PasteLine[]) => void
  source: ReadFile | null
  /** 새 이력서만 — 문서 제목(파일 이름에서 시작한다). */
  title?: string
  onTitle?: (t: string) => void
  busy: boolean
  replacing: boolean
  onSave: () => void
  onFill: () => void
  onAgain: () => void
  onCancel: () => void
}) {
  const [menu, setMenu] = useState<number | null>(null)
  const [editing, setEditing] = useState<number | null>(null)
  useEffect(() => {
    if (menu == null) return
    const close = (e: Event) => {
      if (e instanceof KeyboardEvent && e.key !== 'Escape') return
      if (e instanceof MouseEvent && (e.target as HTMLElement).closest('[data-line-menu]')) return
      setMenu(null)
    }
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', close)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', close)
    }
  }, [menu])

  const set = (id: number, patch: Partial<PasteLine>) => onLines(lines.map((l) => (l.id === id ? { ...l, ...patch } : l)))
  const moveTo = (id: number, tag: Tag) => {
    set(id, { tag, heading: false })
    setMenu(null)
  }
  const result = pastedSections(lines)
  const body = lines.filter((l) => !l.heading)
  const undecided = body.filter((l) => l.tag === 'undecided')
  const dropped = body.filter((l) => l.tag === 'drop')
  const contact = body.filter((l) => l.tag === 'contact')
  const filled = SECTION_KEYS.filter((k) => result.sections[k].trim()).length
  const nothing = !result.sections.career.trim() && !result.sections.project.trim()
  // 정하지 못한 줄이 많으면(칸 제목이 없는 파일) 줄마다 단추 줄을 세우지 않고 한꺼번에 옮기기 + 문서 안 ⋮⋮ 로
  const many = undecided.length > UNDECIDED_INLINE
  const moveAll = (tag: Tag) => onLines(lines.map((l) => (l.tag === 'undecided' && !l.heading ? { ...l, tag } : l)))

  const row = (l: PasteLine, k: Tag) => {
    const bullet = BULLET.test(l.text)
    const text = bullet ? l.text.replace(BULLET, '') : l.text
    const head = (k === 'career' || k === 'project') && isHeadLine(k, l.text)
    const inner = (
      <span className={`group relative block rounded ${menu === l.id ? 'bg-[#f4f3fb]' : ''}`}>
        <button
          type="button"
          data-line-menu
          aria-label={`이 줄을 옮길 칸 — 지금 ${TAG_LABEL[l.tag]}`}
          aria-expanded={menu === l.id}
          onClick={() => setMenu(menu === l.id ? null : l.id)}
          className={`absolute top-[3px] grid h-6 w-5 place-items-center rounded text-[12px] tracking-[-2px] text-[#c4c4c4] hover:bg-[#eee] hover:text-[#666] focus-visible:text-[#666] ${bullet ? '-left-[42px]' : '-left-[24px]'}`}
        >
          ⋮⋮
        </button>
        {editing === l.id ? (
          <LineEditor text={l.text} onDone={(t) => {
            setEditing(null)
            if (t !== l.text) set(l.id, { text: t })
          }} />
        ) : (
          <span role="button" tabIndex={0} onClick={() => setEditing(l.id)} onKeyDown={(e) => e.key === 'Enter' && setEditing(l.id)}
            className={`cursor-text rounded hover:bg-[#fafafa] ${head ? 'font-bold' : ''}`}>
            {text}
          </span>
        )}
        {menu === l.id && (
          <span data-line-menu className="absolute left-0 top-full z-20 mt-1 flex w-[min(330px,80vw)] flex-wrap items-center gap-1 rounded-[10px] border border-(--color-border) bg-white p-2 text-[12.5px] leading-snug shadow-[0_6px_20px_rgba(0,0,0,0.12)]">
            <b className="w-full px-0.5 pb-1 text-xs font-normal text-(--color-muted)">이 줄을 옮길 칸</b>
            {MOVE_TO.map((t) => (
              <button key={t} type="button" onClick={() => moveTo(l.id, t)} aria-pressed={l.tag === t}
                className={`rounded-[13px] border px-2.5 py-1 ${l.tag === t ? 'border-(--color-navy) bg-(--color-navy) text-white' : 'border-[#d8d8d8] bg-white text-(--color-text)'}`}>
                {TAG_LABEL[t]}
              </button>
            ))}
            <button type="button" onClick={() => moveTo(l.id, 'drop')} className="rounded-[13px] border border-[#f0c7c2] px-2.5 py-1 text-[#c0392b]">
              빼기
            </button>
          </span>
        )}
      </span>
    )
    return { bullet, node: inner }
  }

  const nodesOf = (mine: PasteLine[], k: Tag) => {
    const out: React.ReactNode[] = []
    let list: React.ReactNode[] = []
    const flush = () => {
      if (list.length) out.push(<ul key={`u${out.length}`} className="list-disc pl-5">{list}</ul>)
      list = []
    }
    for (const l of mine) {
      const r = row(l, k)
      if (r.bullet) list.push(<li key={l.id} className="my-0.5">{r.node}</li>)
      else {
        flush()
        out.push(<div key={l.id} className={`my-0.5 ${l.gapBefore ? 'mt-2.5' : ''}`}>{r.node}</div>)
      }
    }
    flush()
    return out
  }

  const section = (k: (typeof SECTION_KEYS)[number]) => {
    const out = nodesOf(body.filter((l) => l.tag === k), k)
    return (
      <section key={k} aria-label={SECTION_LABEL[k]} className="pt-6 first:pt-0">
        <h3 className="mb-1.5 flex items-baseline gap-2 text-[13px] font-bold tracking-[0.5px] text-[#999]">
          {SECTION_LABEL[k]} <span className="text-xs font-normal tracking-normal text-[#bbb]">{charCount(result.sections[k]).toLocaleString()}자</span>
        </h3>
        {out.length ? out : <p className="text-[#bbb]">비어 있어요 — 다른 칸의 줄을 ⋮⋮ 로 옮겨 올 수 있어요</p>}
      </section>
    )
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-x-3.5 gap-y-2 rounded-xl border border-[#cfe8da] bg-[#f2faf6] px-4 py-3 text-sm">
        <span className="min-w-0 break-keep text-(--color-text)">
          {source ? (
            <>
              <b className="break-all text-[#0f7b4a]">{source.name}</b>에서 가져왔어요 · {source.pages ? `${source.pages}쪽 ` : ''}
              {source.lines}줄 · 칸 {filled}개를 채웠어요{source.ocr ? ' · 그림 속 글자를 읽어서 틀린 글자가 있을 수 있어요' : ''}
            </>
          ) : (
            <>붙여넣은 글에서 가져왔어요 · {body.length}줄 · 칸 {filled}개를 채웠어요</>
          )}
        </span>
        <span className="flex flex-wrap gap-2 sm:ml-auto">
          <button type="button" className={pillLine} onClick={onCancel}>
            취소
          </button>
          <button type="button" className={pillFill} disabled={busy || nothing} onClick={onSave}>
            {busy ? '저장 중…' : '이대로 저장'}
          </button>
        </span>
        {source && source.notes.length > 0 && <p className="w-full text-[12.5px] text-[#5b6b62]">{source.notes.join(' ')}</p>}
      </div>

      {onTitle && (
        <label className="block">
          <span className="sr-only">이력서 이름</span>
          <input value={title ?? ''} onChange={(e) => onTitle(e.target.value)} placeholder="이력서 이름"
            className="w-full border-0 bg-transparent text-2xl font-bold text-(--color-text) outline-none placeholder:text-[#ccc]" />
        </label>
      )}

      {many && (
        <div role="region" aria-label="확인할 줄" className="rounded-xl border border-[#f1d9b5] bg-[#fff8ee] px-4 py-3 text-[13.5px]">
          <b>칸을 정하지 못한 줄 {undecided.length}개</b>
          {filled === 0
            ? ' — 이력서 칸 제목(자기소개·경력사항 등)을 찾지 못했어요. 이력서 파일이 맞는지 확인해 주세요.'
            : ' — 문서 맨 아래 ‘정하지 못한 줄’에서 ⋮⋮ 로 한 줄씩 옮기거나, 한꺼번에 옮겨요.'}
          <p className="mt-2 flex flex-wrap items-center gap-1.5">
            <span className="text-(--color-muted)">한꺼번에</span>
            {MOVE_TO.map((t) => (
              <button key={t} type="button" onClick={() => moveAll(t)} className="h-7 rounded-[14px] border border-[#d8d8d8] bg-white px-2.5 text-[12.5px]">
                모두 {TAG_LABEL[t]}{euro(TAG_LABEL[t])}
              </button>
            ))}
            <button type="button" onClick={() => moveAll('drop')} className="h-7 rounded-[14px] border border-[#f0c7c2] bg-white px-2.5 text-[12.5px] text-[#c0392b]">
              모두 빼기
            </button>
          </p>
        </div>
      )}

      {!many && undecided.length > 0 && (
        <div role="region" aria-label="확인할 줄" className="rounded-xl border border-[#f1d9b5] bg-[#fff8ee] px-4 py-3 text-[13.5px]">
          <b>확인할 것 {undecided.length}개</b> — 어느 칸인지 모르겠는 줄이에요. 칸을 고르거나 빼 주세요.
          <ul className="mt-2 space-y-2">
            {undecided.map((l) => (
              <li key={l.id} className="flex flex-wrap items-center gap-1.5">
                <q className="min-w-0 max-w-full truncate rounded-md border border-(--color-border) bg-white px-2 py-0.5 [quotes:none]">{l.text}</q>
                {MOVE_TO.map((t) => (
                  <button key={t} type="button" onClick={() => moveTo(l.id, t)} className="h-7 rounded-[14px] border border-[#d8d8d8] bg-white px-2.5 text-[12.5px]">
                    {TAG_LABEL[t]}
                  </button>
                ))}
                <button type="button" onClick={() => moveTo(l.id, 'drop')} className="h-7 rounded-[14px] border border-[#f0c7c2] bg-white px-2.5 text-[12.5px] text-[#c0392b]">
                  빼기
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_17rem]">
        <div className="min-w-0 pl-6 text-[15px] leading-[1.85] text-(--color-text) [overflow-wrap:anywhere]">
          {SECTION_KEYS.map(section)}
          {many && (
            <section aria-label="정하지 못한 줄" className="pt-6">
              <h3 className="mb-1.5 text-[13px] font-bold tracking-[0.5px] text-[#b26a00]">정하지 못한 줄 <span className="text-xs font-normal tracking-normal">저장하지 않아요 — ⋮⋮ 로 칸에 옮겨요</span></h3>
              {nodesOf(undecided, 'undecided')}
            </section>
          )}
          {dropped.length > 0 && (
            <details className="mt-6 text-sm text-(--color-muted)">
              <summary className="cursor-pointer">뺀 줄 {dropped.length}개 — 저장하지 않아요</summary>
              <ul className="mt-2 space-y-1">
                {dropped.map((l) => (
                  <li key={l.id} className="flex flex-wrap items-center gap-2">
                    <span className="min-w-0 break-words line-through">{l.text}</span>
                    <button type="button" className={mutedLink} onClick={() => moveTo(l.id, 'undecided')}>
                      되돌리기
                    </button>
                  </li>
                ))}
              </ul>
            </details>
          )}
        </div>
        <aside aria-label="가져온 결과" className="space-y-3 lg:sticky lg:top-4 lg:self-start">
          <h4 className="text-sm font-bold text-(--color-text)">가져온 결과</h4>
          <ul className="text-[13.5px]">
            {SECTION_KEYS.map((k) => (
              <li key={k} className="flex justify-between border-t border-(--color-border-soft) py-2">
                {SECTION_LABEL[k]} <span className="text-[12.5px] tabular-nums text-(--color-muted)">{charCount(result.sections[k]).toLocaleString()}자</span>
              </li>
            ))}
          </ul>
          <div className="rounded-lg bg-(--color-band) px-3 py-2.5 text-[13px]">
            <p className="font-medium text-(--color-text)">
              연락처 <span className="ml-1 text-(--color-navy)">AI에 보내지 않아요</span>
            </p>
            {contact.length ? (
              <ul className="mt-1 space-y-0.5 pl-6">
                {contact.map((l) => (
                  <li key={l.id}>{row(l, 'contact').node}</li>
                ))}
              </ul>
            ) : (
              <p className="mt-1 text-(--color-muted)">비어 있어요</p>
            )}
          </div>
          <p className="break-keep text-[12.5px] leading-relaxed text-(--color-muted)">
            저장하면 이 문서에 바로 검토 메모(보완 필요·추가 내용 필요·잘된 점)가 붙어요.
            {replacing && ' 칸별로 쓰던 글은 이 글로 바뀌어요.'}
          </p>
          <div className="flex flex-wrap gap-x-4 gap-y-1">
            <button type="button" className={mutedLink} onClick={onAgain}>
              {source ? '다른 파일 올리기' : '다시 붙여넣기'}
            </button>
            <button type="button" className={mutedLink} onClick={onFill}>
              칸별로 쓰기로 열기
            </button>
          </div>
        </aside>
      </div>
      {nothing && <p className="break-keep text-sm text-[#c0392b]">경력이나 프로젝트 칸이 비어 있어요. 줄을 ⋮⋮ 로 옮겨 주세요.</p>}
    </div>
  )
}

/** 한 줄을 그 자리에서 고친다 — 테두리 없는 글상자가 글 길이만큼 늘어난다. Enter·바깥을 누르면 끝, Esc 는 되돌린다. */
function LineEditor({ text, onDone }: { text: string; onDone: (t: string) => void }) {
  const ref = useRef<HTMLTextAreaElement>(null)
  const [value, setValue] = useState(text)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${el.scrollHeight}px`
  }, [value])
  useLayoutEffect(() => {
    ref.current?.focus()
  }, [])
  return (
    <textarea
      ref={ref}
      value={value}
      rows={1}
      aria-label="이 줄 고치기"
      onChange={(e) => setValue(e.target.value.replace(/\n/g, ' '))}
      onBlur={() => onDone(value.trim() ? value : text)}
      onKeyDown={(e) => {
        if (e.key === 'Enter') {
          e.preventDefault()
          onDone(value.trim() ? value : text)
        } else if (e.key === 'Escape') onDone(text)
      }}
      className="block w-full resize-none rounded bg-[#f6f5fc] px-1 text-base leading-[1.85] text-(--color-text) outline-none ring-2 ring-(--color-navy)/25 sm:text-[15px]"
    />
  )
}
