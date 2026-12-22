import { reviewApi, ReviewError, type FileRead } from '../api'

export type ReadFile = FileRead & { name: string }

export const FILE_MAX = 10 * 1024 * 1024
export const FILE_ACCEPT = '.pdf,.docx,.hwp,.hwpx,.txt,.md,.png,.jpg,.jpeg,.webp'
const TITLE_MAX = 40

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

export class FileReadError extends Error {}

function base64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader()
    r.onload = () => resolve(String(r.result).split(',', 2)[1] ?? '')
    r.onerror = () => reject(r.error)
    r.readAsDataURL(file)
  })
}

/** 파일 → 글(서버가 메모리에서 글자만 읽고 파일은 버린다). 실패는 화면 문구를 담은 FileReadError 로 던진다. */
export async function readResumeFile(file: File): Promise<ReadFile> {
  if (file.size === 0) throw new FileReadError(FILE_ERROR.empty)
  if (file.size > FILE_MAX) throw new FileReadError(FILE_ERROR.too_big)
  try {
    const r = await reviewApi.readFile(file.name, await base64(file))
    return { ...r, name: file.name }
  } catch (e) {
    if (e instanceof ReviewError) throw new FileReadError(FILE_ERROR[e.code] ?? '파일을 읽지 못했어요. 잠시 뒤에 다시 올려 주세요.')
    throw new FileReadError('파일을 읽지 못했어요.')
  }
}

/** 새 이력서의 이름 — 파일 이름에서 확장자·밑줄을 뺀다(노션이 가져온 파일 이름을 문서 제목으로 쓰는 것처럼). */
export function titleFromFile(name: string): string {
  const base = name.replace(/\.[a-z0-9]{1,5}$/i, '').replace(/[_]+/g, ' ').replace(/\s+/g, ' ').trim()
  return Array.from(base || '이력서').slice(0, TITLE_MAX).join('')
}

/** 끌어다 놓은 것이 파일인가(글·링크를 끌 때는 덮개를 띄우지 않는다). */
export function hasFiles(dt: DataTransfer | null): boolean {
  return !!dt && Array.from(dt.types).includes('Files')
}
