import { useState } from 'react'

/**
 * 가입 동의 두 개(필수) — 만 14세 이상(개인정보 보호법 제22조의2), 개인정보 수집·이용(펼치기).
 * 값은 서버로 보내 기록한다(AppSec spec_v1 §5.5, F12). 동의문 버전은 서버의 AUTH_CONSENT_VERSION.
 */
export function Consents({
  social,
  age14,
  privacy,
  onAge14,
  onPrivacy,
}: {
  social: boolean
  age14: boolean
  privacy: boolean
  onAge14: (v: boolean) => void
  onPrivacy: (v: boolean) => void
}) {
  const [open, setOpen] = useState(false)
  const items = social
    ? '소셜 서비스 회원 식별값, 이름(닉네임), 이메일(제공에 동의한 경우), 로그인 기록(시각·IP 앞부분·브라우저 종류)'
    : '이메일, 이름, 비밀번호(되돌릴 수 없는 해시로만), 로그인 기록(시각·IP 앞부분·브라우저 종류), 내가 적은 지원 기록·이력서 메모'
  return (
    <div className="mt-4 space-y-2 text-[13px] leading-5 text-[#474747]">
      <label className="flex items-start gap-2">
        <input type="checkbox" checked={age14} onChange={(e) => onAge14(e.target.checked)} className="mt-[3px]" />
        <span>
          <b>[필수]</b> 만 14세 이상입니다
        </span>
      </label>
      <div>
        <label className="flex items-start gap-2">
          <input type="checkbox" checked={privacy} onChange={(e) => onPrivacy(e.target.checked)} className="mt-[3px]" />
          <span className="flex-1">
            <b>[필수]</b> 개인정보 수집·이용 동의
          </span>
          <button type="button" onClick={() => setOpen((v) => !v)} className="text-[12px] text-[#666] underline">
            {open ? '접기' : '자세히'}
          </button>
        </label>
        {open && (
          <dl className="mt-2 space-y-1 rounded-md bg-[#f7f7f7] p-3 text-[12px] text-[#555]">
            <div>
              <dt className="inline font-medium">항목: </dt>
              <dd className="inline">{items}</dd>
            </div>
            <div>
              <dt className="inline font-medium">목적: </dt>
              <dd className="inline">회원 식별과 로그인, 내 지원 기록 제공, 부정 로그인 방지</dd>
            </div>
            <div>
              <dt className="inline font-medium">보유: </dt>
              <dd className="inline">
                탈퇴하면 바로 삭제해요. 보안 기록은 1년 보관 뒤 삭제하고, 탈퇴하면 계정과의 연결을 끊어요(익명화).
              </dd>
            </div>
            <div className="text-[#777]">동의를 거부할 수 있으며, 거부하면 회원 기능을 쓸 수 없어요.</div>
          </dl>
        )}
      </div>
    </div>
  )
}
