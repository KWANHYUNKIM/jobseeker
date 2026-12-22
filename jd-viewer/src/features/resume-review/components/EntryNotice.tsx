import type { ConsentKind, Consents } from '../api'

/**
 * 처음 저장하기 전 안내(체크 없음 — 알리는 글) + 선택 동의 두 줄(기본 꺼짐. 둘 다 꺼 두어도 저장과 점검은 된다).
 *
 * 문구와 판(version)은 **서버가 준다**(`GET /consents` · `GET /resumes/{id}` 의 `consents`) — 서버가 그 글의 해시를
 * 같이 남기므로 화면이 문구를 따로 들고 있지 않는다. 서버의 지금 문구는 초안이고(Privacy 확정 전) 글이 바뀌면 판이 오른다.
 *
 * ⚠ PLACEHOLDER — 아래 `FALLBACK_*` 는 서버가 문구를 주지 못했을 때만 보이는 **임시 문구**다(Privacy 가 확정한 글이 아니다).
 * 이때는 선택 동의 줄을 그리지 않는다(문구 없이 동의를 받지 않는다).
 */
const FALLBACK_TITLE = '처음 저장하기 전에 알려 드려요' // PLACEHOLDER
const FALLBACK_BODY = '적은 글은 저장해 두고 AI 점검에 써요. 연락처 칸은 AI에 보내지 않아요.' // PLACEHOLDER

export type OptionalKind = Exclude<ConsentKind, 'resume_notice'>
export type OptionalConsents = Record<OptionalKind, boolean>
const OPTIONAL_KINDS: OptionalKind[] = ['improve', 'gold_text']

/** 서버 문구의 첫 줄은 제목, 나머지는 본문. */
function split(wording: string): { head: string; rest: string } {
  const [head, ...rest] = wording.split('\n')
  return { head: head.trim(), rest: rest.join('\n').trim() }
}

export function EntryNotice({
  consents,
  value,
  onChange,
  busy,
}: {
  consents: Consents
  /** 선택 동의 두 줄의 지금 값. 안 주면 선택 동의 줄을 그리지 않는다(안내만). */
  value?: OptionalConsents
  onChange?: (kind: OptionalKind, on: boolean) => void
  busy?: boolean
}) {
  const notice = consents.resume_notice ? split(consents.resume_notice.wording) : { head: FALLBACK_TITLE, rest: FALLBACK_BODY }
  return (
    <section aria-labelledby="rr-notice-title" className="rounded-lg bg-(--color-band) px-4 py-4">
      <h3 id="rr-notice-title" className="text-base font-bold text-(--color-text)">
        {notice.head}
      </h3>
      <p className="mt-1 whitespace-pre-line break-keep text-sm leading-[22px] text-(--color-text)">{notice.rest}</p>
      {/* PLACEHOLDER — 안내 끝의 '개인정보 처리방침' 링크 자리(UX-31). 사이트에 그 주소가 아직 없다(Phase 0 에서 생긴다) —
          없는 주소로 가는 링크를 걸지 않는다. 주소가 생기면 여기에 <a> 를 넣는다. */}
      {value && onChange && <OptionalRows consents={consents} value={value} onChange={onChange} busy={busy} />}
    </section>
  )
}

/** 선택 동의 두 줄 — 진짜 체크박스. 문구 첫 줄이 이름, 나머지는 '자세히'로 편다. */
export function OptionalRows({ consents, value, onChange, busy }: { consents: Consents; value: OptionalConsents; onChange: (kind: OptionalKind, on: boolean) => void; busy?: boolean }) {
  const rows = OPTIONAL_KINDS.filter((k) => consents[k])
  if (!rows.length) return null
  return (
    <ul className="mt-3 space-y-3">
      {rows.map((k) => {
        const t = split(consents[k]!.wording)
        return (
          <li key={k}>
            <label className="flex min-h-6 items-start gap-2 text-sm text-(--color-text)">
              <input type="checkbox" className="mt-[3px] h-4 w-4 shrink-0" checked={value[k]} disabled={busy} onChange={(e) => onChange(k, e.target.checked)} />
              <span className="min-w-0 break-keep">
                {t.head}
                <span className="ml-2 text-(--color-muted)">{value[k] ? '켜짐' : '꺼짐'} · 꺼 두어도 저장과 점검은 돼요</span>
              </span>
            </label>
            {t.rest && (
              <details className="ml-6 mt-1">
                <summary className="cursor-pointer text-sm text-(--color-muted)">자세히</summary>
                <p className="mt-1 whitespace-pre-line break-keep text-sm leading-[22px] text-(--color-muted)">{t.rest}</p>
              </details>
            )}
          </li>
        )
      })}
    </ul>
  )
}
