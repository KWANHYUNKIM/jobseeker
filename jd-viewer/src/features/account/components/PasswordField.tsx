import { useState } from 'react'
import { PW_MAX, PW_MIN, pwLength } from '../utils/auth'

/** 비밀번호 칸 — 보기/숨기기, 붙여넣기 허용(막지 않는다), 새 비밀번호면 'PW_MIN자 이상' 안내와 글자 수. */
export function PasswordField({
  label,
  value,
  onChange,
  isNew,
  autoComplete,
}: {
  label: string
  value: string
  onChange: (v: string) => void
  isNew?: boolean
  autoComplete: string
}) {
  const [show, setShow] = useState(false)
  const n = pwLength(value)
  return (
    <label className="mt-3 block text-sm text-[#474747]">
      {label}
      <span className="relative mt-1 block">
        <input
          className="h-11 w-full rounded-lg border border-[#dcdcdc] bg-white px-3 pr-16 text-[15px] text-[#272727] outline-none focus:border-(--color-navy)"
          type={show ? 'text' : 'password'}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          required
          maxLength={isNew ? PW_MAX * 2 : 1024}
          autoComplete={autoComplete}
        />
        <button
          type="button"
          onClick={() => setShow((v) => !v)}
          aria-label={show ? '비밀번호 숨기기' : '비밀번호 보기'}
          className="absolute right-2 top-1/2 -translate-y-1/2 rounded px-2 py-1 text-[12px] text-[#666] hover:bg-[#f4f4f4]"
        >
          {show ? '숨기기' : '보기'}
        </button>
      </span>
      {isNew && (
        <span className="mt-1 flex justify-between text-[12px] text-[#999]">
          <span>{PW_MIN}자 이상 · 길수록 안전해요</span>
          <span className={n >= PW_MIN && n <= PW_MAX ? 'text-[#2e9b57]' : ''}>
            {n}/{PW_MIN}자
          </span>
        </span>
      )}
    </label>
  )
}
