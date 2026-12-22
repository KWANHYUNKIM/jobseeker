import { useId, useRef, useState, type DragEvent } from 'react'
import { reviewApi, ReviewError, type FileRead } from '../api'
import { alertText, hintText, pillFill } from './styles'

export type ReadFile = FileRead & { name: string }

const FILE_MAX = 10 * 1024 * 1024
const ACCEPT = '.pdf,.docx,.hwp,.hwpx,.txt,.md,.png,.jpg,.jpeg,.webp'

/** 서버가 돌려준 코드 → 화면 문구(서버 문구는 쓰지 않는다 — 우리 쪽 표로 고른다). */
const FILE_ERROR: Record<string, string> = {
  too_big: '10MB보다 큰 파일은 올릴 수 없어요.',
  unsupported: 'PDF·워드(docx)·한글(hwp·hwpx)·그림·글 파일만 읽을 수 있어요. 옛 워드(doc)는 docx 나 PDF로 저장해 올려 주세요.',
  no_text: '파일에서 글자를 찾지 못했어요. 그림으로만 된 파일이면 ‘글 붙여넣기’를 써 주세요.',
  locked: '암호가 걸렸거나 배포용으로 잠긴 문서예요. 암호를 풀거나 PDF로 저장해 올려 주세요.',
  broken: '파일을 열 수 없어요. 원래 프로그램에서 다시 저장해 올려 주세요.',
  no_ocr: '그림 속 글자를 읽는 기능이 지금 꺼져 있어요. ‘글 붙여넣기’를 써 주세요.',
  ocr_timeout: '그림 속 글자를 읽는 데 너무 오래 걸렸어요. 글이 든 PDF로 올려 주세요.',
  empty: '빈 파일이에요.',
}

const SITES: [string, string][] = [
  ['사람인', '이력서 관리 → 이력서 보기 → PDF 저장'],
  ['잡코리아', '이력서 관리 → 미리보기 → PDF 다운로드'],
  ['원티드', '이력서 → 이력서 열기 → 다운로드'],
  ['링크드인', '내 프로필 → 더 보기 → PDF로 저장'],
]

function base64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader()
    r.onload = () => resolve(String(r.result).split(',', 2)[1] ?? '')
    r.onerror = () => reject(r.error)
    r.readAsDataURL(file)
  })
}

/**
 * 시안 v9 — 이력서 파일을 끌어다 놓거나 골라서 글을 꺼낸다(PDF·워드·한글 hwp/hwpx·그림·글).
 * 서버가 메모리에서 글자만 읽고 파일은 버린다. 꺼낸 글은 붙여넣기와 같은 '나누기 확인'으로 간다.
 */
export function FileImport({ onRead }: { onRead: (r: ReadFile) => void }) {
  const uid = useId()
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)
  const [reading, setReading] = useState<string | null>(null)
  const [error, setError] = useState('')

  const take = async (file: File | undefined) => {
    if (!file || reading) return
    setError('')
    if (file.size > FILE_MAX) {
      setError(FILE_ERROR.too_big)
      return
    }
    setReading(file.name)
    try {
      const r = await reviewApi.readFile(file.name, await base64(file))
      onRead({ ...r, name: file.name })
    } catch (e) {
      setError(e instanceof ReviewError ? (FILE_ERROR[e.code] ?? '파일을 읽지 못했어요. 잠시 뒤에 다시 올려 주세요.') : '파일을 읽지 못했어요.')
    } finally {
      setReading(null)
      if (input.current) input.current.value = ''
    }
  }
  const drop = (e: DragEvent) => {
    e.preventDefault()
    setOver(false)
    void take(e.dataTransfer.files[0])
  }

  return (
    <div className="space-y-4">
      <div
        onDragOver={(e) => {
          e.preventDefault()
          setOver(true)
        }}
        onDragLeave={() => setOver(false)}
        onDrop={drop}
        className={`rounded-[14px] border-2 border-dashed px-5 py-8 text-center transition-colors ${over ? 'border-(--color-navy) bg-[#f1f0f8]' : 'border-[#cfcbe8] bg-[#faf9fe]'}`}
      >
        {reading ? (
          <p role="status" className="text-sm text-(--color-text)">
            <b className="block text-base">‘{reading}’ 읽는 중…</b>
            <span className="text-(--color-muted)">그림으로 된 쪽은 글자를 읽느라 조금 더 걸려요.</span>
          </p>
        ) : (
          <>
            <p className="text-base font-bold text-(--color-text)">이력서 파일을 여기에 끌어다 놓으세요</p>
            <p className={`mt-1 ${hintText}`}>PDF · 워드(docx) · 한글(hwp·hwpx) · 그림 · 글 파일 · 10MB까지 · 파일은 저장하지 않고 글자만 읽어요</p>
            <label htmlFor={`${uid}-file`} className={`${pillFill} mt-3 cursor-pointer`}>
              파일 고르기
            </label>
            <input id={`${uid}-file`} ref={input} type="file" accept={ACCEPT} className="sr-only" onChange={(e) => void take(e.target.files?.[0])} />
          </>
        )}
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
