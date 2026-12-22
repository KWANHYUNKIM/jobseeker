import { useId, useMemo, useState } from 'react'
import { pastedSections, tagCounts, tagLines, TAG_LABEL, TAG_ORDER, type PasteLine, type Tag } from '../utils/pasteSplit'
import { charCount, SECTION_KEYS, SECTION_LABEL } from '../utils/sections'
import { FileImport, type ReadFile } from './FileImport'
import { field, hintText, labelText, mutedLink, pillFill, pillLine } from './styles'

const PASTE_MAX = 40000

/**
 * 시안 C·v9 — 파일을 올리거나 붙여넣고 나누기(폼 A 의 두 번째 입구 '파일·글로 채우기').
 * ① 붙여넣기 → ② 줄마다 칸 확인(이 브라우저 안의 글자 규칙, AI 아님·네트워크 없음) → 이대로 저장 / 칸별로 고치기.
 * 붙여넣은 원문은 이 컴포넌트의 메모리에만 있다(자동 저장도 하지 않는다).
 */
export function PasteSplit({
  busy,
  replacing,
  onSaveAsIs,
  onFill,
  onCancel,
}: {
  busy: boolean
  /** 폼에 이미 적어 둔 것이 있나 — '칸별로 고치기'가 그것을 바꾼다고 알린다. */
  replacing: boolean
  onSaveAsIs: (lines: PasteLine[]) => void
  onFill: (lines: PasteLine[]) => void
  onCancel: () => void
}) {
  const uid = useId()
  const [text, setText] = useState('')
  const [lines, setLines] = useState<PasteLine[] | null>(null)
  const [mode, setMode] = useState<'file' | 'paste'>('file')
  const [source, setSource] = useState<ReadFile | null>(null)
  const counts = useMemo(() => (lines ? tagCounts(lines) : null), [lines])
  const result = useMemo(() => (lines ? pastedSections(lines) : null), [lines])

  const fromFile = (r: ReadFile) => {
    setSource(r)
    setText(r.text)
    setLines(tagLines(r.text))
  }
  const again = () => {
    setLines(null)
    setSource(null)
    setText('')
  }

  if (!lines)
    return (
      <div className="space-y-3">
        <ol className="flex flex-wrap gap-x-4 text-sm text-(--color-muted)" aria-label="단계">
          <li aria-current="step" className="font-medium text-(--color-navy)">
            1 가져오기
          </li>
          <li>2 나누기 확인</li>
          <li>3 저장</li>
        </ol>
        <h3 className="text-lg font-bold text-(--color-text)">이미 쓴 이력서로 채우기</h3>
        <p className={hintText}>파일이나 글에서 줄마다 소개·경력·프로젝트·기술·학력 칸을 나눠요. 다음 화면에서 틀린 줄만 고치면 돼요. 올린 파일과 붙여넣은 원문은 저장하지 않아요.</p>
        <div role="tablist" aria-label="가져오는 방법" className="inline-flex overflow-hidden rounded-[18px] border border-[#d8d8d8]">
          {([['file', '파일 올리기'], ['paste', '글 붙여넣기']] as const).map(([k, label]) => (
            <button key={k} type="button" role="tab" aria-selected={mode === k} onClick={() => setMode(k)}
              className={`h-11 px-4 text-sm sm:h-9 ${mode === k ? 'bg-(--color-navy) font-bold text-white' : 'bg-white text-(--color-text)'}`}>
              {label}
            </button>
          ))}
        </div>
        {mode === 'file' ? (
          <>
            <FileImport onRead={fromFile} />
            <button type="button" className={pillLine} onClick={onCancel}>
              취소
            </button>
          </>
        ) : (
          <>
            <label htmlFor={`${uid}-paste`} className={labelText}>
              이력서 글
            </label>
            <textarea id={`${uid}-paste`} className={`${field} py-2 leading-6`} rows={14} maxLength={PASTE_MAX} value={text} onChange={(e) => setText(e.target.value)} placeholder="PDF·워드·사람인 이력서에서 글을 복사해 붙여넣으세요" />
            <p className="text-[13px] tabular-nums text-(--color-muted)">{charCount(text).toLocaleString()}자</p>
            <div className="flex flex-wrap gap-3">
              <button type="button" className={pillFill} disabled={!text.trim()} onClick={() => setLines(tagLines(text))}>
                줄마다 나누기
              </button>
              <button type="button" className={pillLine} onClick={onCancel}>
                취소
              </button>
            </div>
          </>
        )}
      </div>
    )

  const setTag = (id: number, tag: Tag) => setLines(lines.map((l) => (l.id === id ? { ...l, tag } : l)))
  const undecided = lines.filter((l) => l.tag === 'undecided')
  const kept = lines.filter((l) => !l.heading && l.tag !== 'drop' && l.tag !== 'undecided')
  const nothing = !kept.some((l) => l.tag === 'career' || l.tag === 'project')
  return (
    <div className="space-y-4">
      <ol className="flex flex-wrap gap-x-4 text-sm text-(--color-muted)" aria-label="단계">
        <li>✓ 1 가져오기</li>
        <li aria-current="step" className="font-medium text-(--color-navy)">
          2 나누기 확인
        </li>
        <li>3 저장</li>
      </ol>
      <div>
        {source && (
          <div className="mb-3 flex flex-wrap items-center gap-x-3.5 gap-y-1.5 rounded-xl border border-(--color-border) px-4 py-3 text-sm">
            <b className="min-w-0 break-all text-(--color-text)">{source.name}</b>
            <span className="font-bold text-[#0f7b4a]">
              {source.pages ? `${source.pages}쪽에서 ` : ''}
              {source.lines}줄을 읽었어요{source.ocr ? ' · 그림 속 글자를 읽어서 틀린 글자가 있을 수 있어요' : ''}
            </span>
            <button type="button" className={`${pillLine} sm:ml-auto`} onClick={again}>
              다른 파일 올리기
            </button>
            {source.notes.length > 0 && <p className="w-full rounded-md bg-[#fff7e6] px-2.5 py-1.5 text-[12.5px] text-[#8a5a00]">{source.notes.join(' ')}</p>}
          </div>
        )}
        <h3 className="text-lg font-bold text-(--color-text)">{source ? '파일의 글을 줄마다 칸에 나눴어요' : '붙여넣은 글을 줄마다 칸에 나눴어요'}</h3>
        <p className={`mt-1 ${hintText}`}>제목줄(‘경력사항’ 등) 아래 줄은 그 칸으로, 전화·이메일·링크가 든 줄은 연락처로 갔어요. 틀린 줄은 왼쪽 칸 이름을 바꿔 주세요.</p>
        <p className="mt-2 text-sm font-medium text-(--color-text)">
          {lines.length}줄 ·{' '}
          {TAG_ORDER.filter((t) => t !== 'undecided' && t !== 'drop' && counts![t])
            .map((t) => `${TAG_LABEL[t]} ${counts![t]}`)
            .join(' · ')}
        </p>
        {undecided.length > 0 && (
          <a
            href={`#${uid}-line-${undecided[0].id}`}
            className="text-sm text-(--color-navy) underline underline-offset-2"
            onClick={(e) => {
              e.preventDefault()
              document.getElementById(`${uid}-line-${undecided[0].id}`)?.focus()
            }}
          >
            정하지 못한 줄 {undecided.length} — 칸을 고르거나 ‘빼기’를 고르세요
          </a>
        )}
      </div>
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,22rem)]">
        <div>
          <div className="mb-2 flex items-baseline justify-between">
            <p className={labelText}>{source ? '읽은 글' : '붙여넣은 글'} ({charCount(text).toLocaleString()}자)</p>
            <button type="button" className={mutedLink} onClick={again}>
              {source ? '다시 가져오기' : '다시 붙여넣기'}
            </button>
          </div>
          <ul className="space-y-1.5">
            {lines.map((l, i) => {
              const odd = l.tag === 'undecided'
              return (
                <li key={l.id} className={`flex flex-col gap-1 rounded px-1 py-1 sm:flex-row sm:items-center sm:gap-3 ${odd ? 'bg-[#f1f0f8]' : ''}`}>
                  <label htmlFor={`${uid}-line-${l.id}`} className="sr-only">
                    {i + 1}번째 줄의 칸
                  </label>
                  <select
                    id={`${uid}-line-${l.id}`}
                    className={`${field} mt-0 h-11 w-full shrink-0 sm:h-9 sm:w-32 ${odd ? 'border-dashed border-(--color-navy) text-(--color-navy)' : ''}`}
                    value={l.tag}
                    aria-describedby={`${uid}-text-${l.id}`}
                    onChange={(e) => setTag(l.id, e.target.value as Tag)}
                  >
                    {TAG_ORDER.map((t) => (
                      <option key={t} value={t}>
                        {TAG_LABEL[t]}
                      </option>
                    ))}
                  </select>
                  <span id={`${uid}-text-${l.id}`} className={`min-w-0 break-words text-sm text-(--color-text) ${l.heading ? 'font-bold' : ''} ${l.tag === 'drop' ? 'text-[#767676] line-through' : ''}`}>
                    {l.text}
                    {l.heading && <span className="ml-2 text-[13px] font-normal text-(--color-muted)">제목줄 · 저장 안 함</span>}
                  </span>
                </li>
              )
            })}
          </ul>
        </div>
        <aside aria-label="나눈 결과" className="space-y-3 xl:sticky xl:top-4 xl:self-start">
          <h4 className="text-base font-bold text-(--color-text)">
            나눈 결과 <span className="ml-1 text-[13px] font-normal text-(--color-muted)">칸마다 고칠 수 있어요</span>
          </h4>
          {SECTION_KEYS.map((k) => (
            <div key={k} className="border-t border-(--color-border-soft) pt-2">
              <p className="flex justify-between text-sm font-medium text-(--color-text)">
                {SECTION_LABEL[k]} <span className="text-[13px] font-normal tabular-nums text-(--color-muted)">{charCount(result!.sections[k]).toLocaleString()}자</span>
              </p>
              <p className="mt-1 line-clamp-3 text-[13px] whitespace-pre-line text-(--color-muted)">{result!.sections[k] || '비어 있음'}</p>
            </div>
          ))}
          <div className="rounded-lg bg-(--color-band) px-3 py-2">
            <p className="text-sm font-medium text-(--color-text)">
              연락처 <span className="ml-1 text-[13px] text-(--color-navy)">AI에 보내지 않아요</span>
            </p>
            <p className="mt-1 line-clamp-2 text-[13px] whitespace-pre-line text-(--color-muted)">{result!.contact || '비어 있음'}</p>
          </div>
        </aside>
      </div>
      {nothing && <p className="break-keep text-sm text-[#c0392b]">경력이나 프로젝트 칸으로 간 줄이 없어요. 줄의 칸을 골라 주세요.</p>}
      <div className="flex flex-wrap items-center gap-3 border-t border-(--color-border-soft) pt-4">
        <button type="button" className={pillFill} disabled={busy || nothing} onClick={() => onSaveAsIs(lines)}>
          {busy ? '저장 중…' : '이대로 저장'}
        </button>
        <button type="button" className={pillLine} disabled={busy} onClick={() => onFill(lines)}>
          칸별로 고치기
        </button>
        <button type="button" className={mutedLink} onClick={onCancel}>
          취소
        </button>
      </div>
      <p className={hintText}>
        ‘빼기’를 고른 줄과 정하지 못한 줄, 제목줄은 저장되지 않아요. 올린 파일과 붙여넣은 원문은 저장하지 않아요.
        {replacing && ' ‘칸별로 고치기’를 누르면 지금 칸에 적어 둔 글이 붙여넣은 글로 바뀌어요.'}
      </p>
    </div>
  )
}
