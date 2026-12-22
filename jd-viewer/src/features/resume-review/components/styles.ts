/** 이력서 탭이 같이 쓰는 클래스 — `/me` 의 다른 탭(MyForms·MyView)과 같은 모양. 단추는 폰에서 44px, 넓은 화면에서 36px. */
/** 입력 칸 — 테두리 #8f8f8f(흰 바탕 3.23:1, WCAG 1.4.11)·자리 글자 #767676(4.54:1). 폰은 16px(iOS 확대 방지), 넓은 화면은 14px. R3 P2·P3. */
export const field =
  'mt-1 w-full rounded-lg border border-[#8f8f8f] bg-white px-3 text-base text-(--color-text) placeholder:text-[#767676] aria-[invalid=true]:border-[#c0392b] sm:text-sm'
/** 라벨 13/500 #474747 — 값(14/16, 400, 본문색)과 다른 모양(UX-32). */
export const labelText = 'text-[13px] font-medium text-[#474747]'
/** 칸 밑의 짧은 도움말 13/400. */
export const hintText = 'break-keep text-[13px] text-(--color-muted)'
/** 칸 옆의 작은 글자 단추(위로·아래로·삭제·펼치기) — 폰에서도 44px 높이. */
export const miniBtn = 'inline-flex h-11 min-w-11 items-center justify-center rounded px-2 text-[13px] text-(--color-text) underline-offset-2 hover:underline disabled:text-[#767676] disabled:no-underline sm:h-8 sm:min-w-8'
export const pill = 'inline-flex h-11 shrink-0 items-center justify-center whitespace-nowrap rounded-[22px] px-4 text-sm sm:h-9 sm:rounded-[18px]'
/** 화면에 하나뿐인 주 단추(남색 채움). */
export const pillFill = `${pill} bg-(--color-navy) font-medium text-white disabled:bg-[#e9ecef] disabled:text-(--color-muted)`
export const pillLine = `${pill} border border-[#d8d8d8] bg-white text-(--color-text) hover:border-hover-line disabled:border-[#e9ecef] disabled:bg-[#e9ecef] disabled:text-(--color-muted) disabled:hover:border-[#e9ecef]`
export const textLink = 'text-sm text-(--color-navy) underline underline-offset-2'
export const mutedLink = 'text-sm text-(--color-muted) underline underline-offset-2 hover:text-(--color-text)'
export const alertText = 'break-keep text-sm text-[#c0392b]'
