import { Fragment, type ReactNode } from 'react'
import { placeItems, type Decisions, type Numbered } from '../utils/draft'
import { decisionWord, itemLabel } from '../utils/reviewState'
import { charCount, SECTION_KEYS, SECTION_LABEL, splitBlocks, type SectionKey, type Sections } from '../utils/sections'
import { NumberMark } from './FindingCard'

/**
 * 왼쪽 — 그 버전의 글을 칸별로, 제안이 붙은 문장에는 번호를 단다.
 * 번호가 붙은 줄은 진짜 단추다(Tab 으로 가고 Enter/Space 로 그 제안을 연다). 열려 있는 제안의 줄은 옅은 띠 + 왼쪽 남색 막대,
 * 처리한 줄은 무엇을 골랐는지 글자로 보인다(색만으로 구분하지 않는다).
 */
export function DocumentPane({
  sections,
  contact,
  numbered,
  decisions,
  selectedId,
  onSelect,
  renderUnder,
}: {
  sections: Sections
  contact: string
  numbered: Numbered[]
  decisions: Decisions
  selectedId: number | null
  onSelect: (id: number) => void
  /** 좁은 화면 — 고른 제안의 카드를 그 문장 바로 아래에 편다. */
  renderUnder?: (x: Numbered) => ReactNode
}) {
  return (
    <div className="min-w-0 divide-y divide-(--color-border-soft)">
      {SECTION_KEYS.map((k) => (
        <SectionBlock key={k} k={k} text={sections[k]} list={numbered.filter((x) => x.item.section === k)} decisions={decisions} selectedId={selectedId} onSelect={onSelect} renderUnder={renderUnder} />
      ))}
      <section aria-labelledby="rr-doc-contact" className="pt-5">
        <div className="rounded-lg bg-(--color-band) px-4 py-4">
          <h3 id="rr-doc-contact" className="text-sm font-bold text-(--color-text)">
            연락처 <span className="ml-1 font-medium text-(--color-navy)">AI에 보내지 않아요</span>
          </h3>
          <p className="mt-2 whitespace-pre-wrap break-words text-sm text-(--color-text)">{contact || <span className="text-(--color-muted)">적지 않았어요</span>}</p>
        </div>
      </section>
    </div>
  )
}

function SectionBlock({
  k,
  text,
  list,
  decisions,
  selectedId,
  onSelect,
  renderUnder,
}: {
  k: SectionKey
  text: string
  list: Numbered[]
  decisions: Decisions
  selectedId: number | null
  onSelect: (id: number) => void
  renderUnder?: (x: Numbered) => ReactNode
}) {
  const blocks = splitBlocks(text)
  const { byBlock, loose } = placeItems(text, blocks, list)
  const under = (xs: Numbered[]) => (renderUnder ? xs.filter((x) => x.item.id === selectedId && !decisions[x.item.id]).map((x) => <Fragment key={x.item.id}>{renderUnder(x)}</Fragment>) : null)
  return (
    <section aria-labelledby={`rr-doc-${k}`} className="py-5 first:pt-0">
      <div className="flex items-baseline justify-between gap-3">
        <h3 id={`rr-doc-${k}`} className="text-base font-bold text-(--color-text)">
          {SECTION_LABEL[k]}
        </h3>
        <span className="text-sm tabular-nums text-(--color-muted)">{text ? `${blocks.length}문장 · ${charCount(text).toLocaleString()}자` : '0자'}</span>
      </div>
      {!text.trim() && <p className="mt-2 pl-8 text-sm text-(--color-muted)">적지 않았어요</p>}
      {loose.length > 0 && (
        <div className="mt-2">
          <FlaggedRow xs={loose} text="이 칸 전체에 대한 제안" muted decisions={decisions} selectedId={selectedId} onSelect={onSelect} />
          {under(loose)}
        </div>
      )}
      <div className="mt-2 space-y-0.5">
        {blocks.map((b, i) => {
          const xs = byBlock.get(i)
          if (!xs)
            return (
              <p key={i} className="break-words py-2 pl-8 pr-2 text-base leading-[26px] text-(--color-text)">
                {b.text}
              </p>
            )
          return (
            <div key={i}>
              <FlaggedRow xs={xs} text={b.text} decisions={decisions} selectedId={selectedId} onSelect={onSelect} />
              {under(xs)}
            </div>
          )
        })}
      </div>
    </section>
  )
}

function FlaggedRow({
  xs,
  text,
  muted,
  decisions,
  selectedId,
  onSelect,
}: {
  xs: Numbered[]
  text: string
  muted?: boolean
  decisions: Decisions
  selectedId: number | null
  onSelect: (id: number) => void
}) {
  // 한 문장에 제안이 둘 이상이면, 누를 때 아직 열려 있는 첫 제안으로 간다.
  const firstOpen = xs.find((x) => !decisions[x.item.id])
  const target = firstOpen ?? xs[0]
  const open = !!firstOpen
  const selected = xs.some((x) => x.item.id === selectedId)
  const status = xs
    .map((x) => {
      const d = decisions[x.item.id]
      return d ? decisionWord(d, x.item.kind) : itemLabel(x.item)
    })
    .join(' · ')
  return (
    <button
      type="button"
      id={`rr-row-${target.item.id}`}
      onClick={() => onSelect(target.item.id)}
      aria-pressed={selected}
      aria-label={`${xs.map((x) => `${x.n}번`).join(', ')} 제안: ${text}. ${status}`}
      className={`grid w-full grid-cols-[1.5rem_minmax(0,1fr)_auto] items-start gap-x-2 border-l-2 py-2 pr-2 text-left ${
        open ? 'border-(--color-navy) bg-(--color-band)' : 'border-transparent'
      } ${selected ? 'shadow-[inset_0_0_0_1px_var(--color-navy)]' : ''} hover:bg-hover-bg`}
    >
      <span className="flex flex-col items-center gap-1 pl-1 pt-[3px]">
        {xs.map((x) => (
          <NumberMark key={x.item.id} n={x.n} open={!decisions[x.item.id]} />
        ))}
      </span>
      <span className={`break-words text-base leading-[26px] ${muted ? 'text-(--color-muted)' : 'text-(--color-text)'}`}>{text}</span>
      <span className={`pt-[3px] text-sm ${open ? 'font-medium text-(--color-navy)' : 'text-(--color-muted)'}`}>{status}</span>
    </button>
  )
}
