import { useEffect, useId, useState } from 'react'
import { readResumeFile, FileReadError, type ReadFile } from '../utils/fileRead'
import { tagLines, type PasteLine } from '../utils/pasteSplit'
import { charCount, SECTION_KEYS, SECTION_LABEL } from '../utils/sections'
import { FileImport } from './FileImport'
import { ImportDoc } from './ImportDoc'
import { field, hintText, labelText, pillFill, pillLine } from './styles'

const PASTE_MAX = 40000
const SKELETON = [[92, 70], [80, 88], [86, 64], [60, 72], [40, 30]]

/**
 * 시안 C·v9·v10 — 이미 쓴 이력서로 채우기(폼 A 의 두 번째 입구).
 * ① 파일을 올리거나(화면 어디에든 끌어다 놓기 포함) 글을 붙여넣는다 → ② 읽는 동안 칸 모양이 먼저 보인다 →
 * ③ 줄 고르기 화면 없이 바로 노션식 문서(ImportDoc) → 이대로 저장 / 칸별로 쓰기로 열기.
 * 원문은 이 컴포넌트의 메모리에만 있다(자동 저장도 하지 않는다). `file` 을 주고 열면 바로 그 파일을 읽는다.
 */
export function PasteSplit({
  file = null,
  busy,
  replacing,
  title,
  onTitle,
  onSaveAsIs,
  onFill,
  onCancel,
}: {
  file?: File | null
  busy: boolean
  /** 폼에 이미 적어 둔 것이 있나 — '칸별로 쓰기로 열기'가 그것을 바꾼다고 알린다. */
  replacing: boolean
  /** 새 이력서만 — 문서 맨 위 제목. */
  title?: string
  onTitle?: (t: string) => void
  onSaveAsIs: (lines: PasteLine[]) => void
  onFill: (lines: PasteLine[]) => void
  onCancel: () => void
}) {
  const uid = useId()
  const [text, setText] = useState('')
  const [lines, setLines] = useState<PasteLine[] | null>(null)
  const [mode, setMode] = useState<'file' | 'paste'>('file')
  const [source, setSource] = useState<ReadFile | null>(null)
  const [reading, setReading] = useState<File | null>(file)
  const [fileError, setFileError] = useState('')

  useEffect(() => {
    if (!reading) return
    let live = true
    readResumeFile(reading).then(
      (r) => {
        if (!live) return
        setSource(r)
        setLines(tagLines(r.text))
        setReading(null)
      },
      (e) => {
        if (!live) return
        setFileError(e instanceof FileReadError ? e.message : '파일을 읽지 못했어요.')
        setMode('file')
        setReading(null)
      },
    )
    return () => {
      live = false
    }
  }, [reading])

  const pick = (f: File) => {
    setFileError('')
    setReading(f)
  }
  const again = () => {
    setLines(null)
    setSource(null)
  }

  if (reading)
    return (
      <div className="space-y-2" role="status" aria-live="polite">
        <p className="flex items-center gap-2.5 text-sm text-(--color-text)">
          <span aria-hidden className="h-4 w-4 animate-spin rounded-full border-2 border-[#cfcbe8] border-t-(--color-navy)" />
          <b className="break-all">{reading.name}</b>를 문서로 만드는 중… <span className="text-(--color-muted)">글자 읽기 → 칸 나누기</span>
        </p>
        {SECTION_KEYS.map((k, i) => (
          <div key={k} aria-hidden className="pt-4">
            <p className="mb-2 text-[13px] font-bold text-[#bbb]">{SECTION_LABEL[k]}</p>
            {SKELETON[i].map((w, j) => (
              <span key={j} className="my-2 block h-3 animate-pulse rounded-md bg-[#eee]" style={{ width: `${w}%` }} />
            ))}
          </div>
        ))}
      </div>
    )

  if (lines)
    return (
      <ImportDoc
        lines={lines}
        onLines={setLines}
        source={source}
        title={title}
        onTitle={onTitle}
        busy={busy}
        replacing={replacing}
        onSave={() => onSaveAsIs(lines)}
        onFill={() => onFill(lines)}
        onAgain={again}
        onCancel={onCancel}
      />
    )

  return (
    <div className="space-y-3">
      <h3 className="text-lg font-bold text-(--color-text)">이미 쓴 이력서로 채우기</h3>
      <p className={hintText}>파일을 올리거나 글을 붙여넣으면 바로 이력서 문서로 만들어요. 칸이 틀린 줄만 옮기면 돼요. 올린 파일과 붙여넣은 원문은 저장하지 않아요.</p>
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
          <FileImport onFile={pick} error={fileError} />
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
              문서로 만들기
            </button>
            <button type="button" className={pillLine} onClick={onCancel}>
              취소
            </button>
          </div>
        </>
      )}
    </div>
  )
}
