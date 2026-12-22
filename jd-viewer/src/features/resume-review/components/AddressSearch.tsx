import { useEffect, useId, useRef, useState } from 'react'
import { formatAddress, type PostcodeResult } from '../utils/address'
import { alertText, field, mutedLink, pillFill, pillLine } from './styles'

/**
 * 우편번호·주소 검색 — 다음(카카오) 우편번호 서비스를 이 칸 안에 띄운다(새 창 없음, 열쇠 없음).
 * 스크립트는 '주소 검색'을 눌렀을 때만 받는다. 검색어는 다음 서버로 가고, 우리 서버·AI 로는 가지 않는다.
 * 고른 주소 + 상세 주소(동·호)를 onPick 으로 넘기면 부모가 연락처 칸의 '주소:' 줄에 넣는다.
 */
// t1.daumcdn.net 은 2026-12-20 에 끝난다(서비스 공지) — kakaocdn 주소를 쓴다.
const SCRIPT = 'https://t1.kakaocdn.net/mapjsapi/bundle/postcode/prod/postcode.v2.js'

type DaumPostcode = new (opts: {
  oncomplete: (r: PostcodeResult) => void
  width?: string
  height?: string
}) => { embed: (el: HTMLElement, o?: { autoClose?: boolean }) => void }

declare global {
  interface Window {
    daum?: { Postcode?: DaumPostcode }
  }
}

let loading: Promise<DaumPostcode> | null = null
function loadPostcode(): Promise<DaumPostcode> {
  if (window.daum?.Postcode) return Promise.resolve(window.daum.Postcode)
  if (loading) return loading
  loading = new Promise<DaumPostcode>((resolve, reject) => {
    const s = document.createElement('script')
    s.src = SCRIPT
    s.async = true
    s.onload = () => (window.daum?.Postcode ? resolve(window.daum.Postcode) : reject(new Error('postcode')))
    s.onerror = () => reject(new Error('postcode'))
    document.head.appendChild(s)
  }).catch((e) => {
    loading = null
    throw e
  })
  return loading
}

export function AddressSearch({ onPick, disabled }: { onPick: (address: string, detail: string) => void; disabled?: boolean }) {
  const uid = useId()
  const [open, setOpen] = useState(false)
  const [picked, setPicked] = useState('')
  const [detail, setDetail] = useState('')
  const [failed, setFailed] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const detailRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (!open || picked) return
    let alive = true
    loadPostcode()
      .then((Postcode) => {
        if (!alive || !box.current) return
        box.current.innerHTML = ''
        new Postcode({
          width: '100%',
          height: '100%',
          oncomplete: (r) => setPicked(formatAddress(r)),
        }).embed(box.current, { autoClose: false })
      })
      .catch(() => alive && setFailed(true))
    return () => {
      alive = false
    }
  }, [open, picked])

  // 주소를 고르면 포커스가 다음 iframe 에 남아 있어서, 상세 주소 칸이 그려진 뒤 그쪽으로 옮긴다.
  useEffect(() => {
    if (!picked) return
    window.focus()
    const t = window.setTimeout(() => detailRef.current?.focus(), 50)
    return () => window.clearTimeout(t)
  }, [picked])

  const close = () => {
    setOpen(false)
    setFailed(false)
    setPicked('')
    setDetail('')
  }
  const apply = () => {
    onPick(picked, detail)
    close()
  }

  if (!open)
    return (
      <button type="button" disabled={disabled} onClick={() => setOpen(true)} className={pillLine}>
        주소 검색
      </button>
    )

  return (
    <div className="mt-2 w-full rounded-lg border border-[#d8d8d8] bg-white p-3">
      <div className="mb-2 flex items-center justify-between gap-3">
        <p className="text-sm font-medium text-(--color-text)">{picked ? '상세 주소를 적어 주세요' : '도로명·건물명·지번으로 찾기'}</p>
        <button type="button" onClick={close} className={mutedLink}>
          닫기
        </button>
      </div>
      {picked ? (
        <div className="space-y-2">
          <p className="break-keep text-sm text-(--color-text)">{picked}</p>
          <label htmlFor={`${uid}-detail`} className="sr-only">
            상세 주소
          </label>
          <input
            id={`${uid}-detail`}
            ref={detailRef}
            className={`${field} h-11 sm:h-9`}
            placeholder="동·호수 (예: 304동 604호)"
            value={detail}
            onChange={(e) => setDetail(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault()
                apply()
              }
            }}
          />
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={apply} className={pillFill}>
              연락처에 넣기
            </button>
            <button type="button" onClick={() => setPicked('')} className={pillLine}>
              다시 찾기
            </button>
          </div>
        </div>
      ) : failed ? (
        <p className={alertText}>주소 검색을 불러오지 못했어요. 인터넷 연결을 확인하거나 주소를 직접 적어 주세요.</p>
      ) : (
        <div ref={box} className="h-[420px] w-full" aria-label="주소 검색" />
      )}
      <p className="mt-2 text-xs text-(--color-muted)">주소 검색은 다음(카카오) 우편번호 서비스를 써요. 검색어는 AI에 보내지 않아요.</p>
    </div>
  )
}
