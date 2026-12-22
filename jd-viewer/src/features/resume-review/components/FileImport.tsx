import { useId, useRef, useState, type DragEvent, type ReactNode } from 'react'
import { FILE_ACCEPT, hasFiles } from '../utils/fileRead'
import { alertText, hintText, pillFill } from './styles'

const SITES: [string, string][] = [
  ['사람인', '이력서 관리 → 이력서 보기 → PDF 저장'],
  ['잡코리아', '이력서 관리 → 미리보기 → PDF 다운로드'],
  ['원티드', '이력서 → 이력서 열기 → 다운로드'],
  ['링크드인', '내 프로필 → 더 보기 → PDF로 저장'],
]

/** 파일 고르기 단추(숨은 input) — 목록의 '파일로 가져오기'와 붙여넣기 1단계가 같이 쓴다. */
export function FilePick({ onFile, className, children }: { onFile: (f: File) => void; className: string; children: ReactNode }) {
  const uid = useId()
  const input = useRef<HTMLInputElement>(null)
  return (
    <>
      <label htmlFor={`${uid}-file`} className={`${className} cursor-pointer`}>
        {children}
      </label>
      <input
        id={`${uid}-file`}
        ref={input}
        type="file"
        accept={FILE_ACCEPT}
        className="sr-only"
        onChange={(e) => {
          const f = e.target.files?.[0]
          if (input.current) input.current.value = ''
          if (f) onFile(f)
        }}
      />
    </>
  )
}

/** 시안 v9·v10 — 붙여넣기 1단계의 '파일 올리기' 칸. 읽기는 부른 쪽(PasteSplit)이 한다. */
export function FileImport({ onFile, error }: { onFile: (f: File) => void; error: string }) {
  const [over, setOver] = useState(false)
  const drop = (e: DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    setOver(false)
    const f = e.dataTransfer.files[0]
    if (f) onFile(f)
  }
  return (
    <div className="space-y-4">
      <div
        onDragOver={(e) => {
          if (!hasFiles(e.dataTransfer)) return
          e.preventDefault()
          setOver(true)
        }}
        onDragLeave={() => setOver(false)}
        onDrop={drop}
        className={`rounded-[14px] border-2 border-dashed px-5 py-8 text-center transition-colors ${over ? 'border-(--color-navy) bg-[#f1f0f8]' : 'border-[#cfcbe8] bg-[#faf9fe]'}`}
      >
        <p className="text-base font-bold text-(--color-text)">이력서 파일을 여기에 끌어다 놓으세요</p>
        <p className={`mt-1 ${hintText}`}>PDF · 워드(docx) · 한글(hwp·hwpx) · 그림 · 글 파일 · 10MB까지 · 파일은 저장하지 않고 글자만 읽어요</p>
        <FilePick onFile={onFile} className={`${pillFill} mt-3`}>
          파일 고르기
        </FilePick>
      </div>
      {error && (
        <p role="alert" className={alertText}>
          {error}
        </p>
      )}
      <div>
        <p className="text-sm font-bold text-(--color-text)">다른 사이트에 써 둔 이력서도 PDF로 받아 올리면 돼요</p>
        <ul className="mt-2 grid grid-cols-2 gap-2 lg:grid-cols-4">
          {SITES.map(([site, path]) => (
            <li key={site} className="rounded-[10px] border border-(--color-border) px-3 py-2.5 text-[12.5px] leading-relaxed text-[#444]">
              <b className="block text-[13.5px] text-(--color-text)">{site}</b>
              {path}
            </li>
          ))}
        </ul>
      </div>
      <p className={hintText}>스캔한 그림 PDF·사진도 글자를 읽어 와요(틀린 글자가 있을 수 있어요). 배포용·암호 한글 문서는 한글에서 PDF로 저장해 올려 주세요.</p>
    </div>
  )
}

/**
 * 시안 v10 ① — 화면 어디에든 파일을 끌어다 놓으면 이력서로 가져온다. 파일을 끌 때만 덮개가 뜬다(글·링크는 아님).
 * 안쪽 칸(붙여넣기 1단계)이 먼저 받으면 그 칸이 처리한다(stopPropagation).
 */
export function PageDrop({ onFile, disabled = false, children }: { onFile: (f: File) => void; disabled?: boolean; children: ReactNode }) {
  const [depth, setDepth] = useState(0)
  const on = !disabled && depth > 0
  return (
    <div
      className="relative"
      onDragEnter={(e) => {
        if (disabled || !hasFiles(e.dataTransfer)) return
        e.preventDefault()
        setDepth((d) => d + 1)
      }}
      onDragOver={(e) => {
        if (!disabled && hasFiles(e.dataTransfer)) e.preventDefault()
      }}
      onDragLeave={() => setDepth((d) => Math.max(0, d - 1))}
      onDrop={(e) => {
        if (disabled || !hasFiles(e.dataTransfer)) return
        e.preventDefault()
        setDepth(0)
        const f = e.dataTransfer.files[0]
        if (f) onFile(f)
      }}
    >
      {children}
      {on && (
        <div aria-hidden className="pointer-events-none absolute inset-0 z-40 grid min-h-[320px] place-items-start justify-center rounded-xl border-[3px] border-dashed border-(--color-navy) bg-[rgba(60,55,122,0.08)] pt-24">
          <div className="sticky top-32 rounded-2xl bg-white px-8 py-6 text-center shadow-[0_6px_30px_rgba(0,0,0,0.15)]">
            <p className="text-lg font-bold text-(--color-text)">여기에 놓으면 이력서 문서로 만들어요</p>
            <p className="mt-1 text-[13px] text-(--color-muted)">PDF · 워드 · 한글(hwp·hwpx) · 사진 · 글 파일 — 파일은 저장하지 않고 글자만 읽어요</p>
          </div>
        </div>
      )}
    </div>
  )
}
