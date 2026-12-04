import { useEffect, useState } from 'react'
import { navigate } from '../../../utils/navigation'
import { accountApi } from '../api'
import { PENDING_EVENT, promptOff, readPending, setPromptOff } from '../utils/pendingApply'

/**
 * 연동 관리 › 알바·채용 사이트 — 당근·알바천국·알바몬이 '어떻게' 이어져 있는지 보여 준다.
 * 이 사이트들은 바깥 서비스용 API 가 없고, 당근 약관은 자동화 도구로 데이터를 모으는 것을 금지한다
 * (서비스 이용 약관 '데이터베이스에 대한 보호'). 그래서 자동 연동이 아니라 '직접 기록' 방식이다:
 *  ① 우리 화면에서 원문으로 지원하러 나갔다 돌아오면 묻기(팝업) ② 받은 연락 붙여넣기 → 메시지함(공고 자동 찾기)
 * 여기서 사이트별로 기록된 지원·메시지 수와 원문 지원 내역 바로가기, 팝업 켜기/끄기를 둔다.
 */
type Site = { key: string; name: string; prefix: string; history?: string }
const SITES: Site[] = [
  { key: 'daangn', name: '당근알바', prefix: 'daangn-', history: 'https://jobs.daangn.com/me/applications' },
  { key: 'albacheonguk', name: '알바천국', prefix: 'albacheonguk-' },
  { key: 'albamon', name: '알바몬', prefix: 'albamon-' },
]
const SENDER: Record<string, string> = { daangn: '당근', albacheonguk: '알바천국', albamon: '알바몬' }

export function SiteConnections() {
  const [apps, setApps] = useState<Record<string, number> | null>(null)
  const [msgs, setMsgs] = useState<Record<string, number>>({})
  const [off, setOff] = useState(promptOff)
  const [waiting, setWaiting] = useState(() => readPending().length)

  useEffect(() => {
    let live = true
    accountApi.my().then(
      (d) => {
        if (!live) return
        const c: Record<string, number> = {}
        for (const s of SITES) c[s.key] = d.applications.filter((a) => a.ref_id?.startsWith(s.prefix)).length
        setApps(c)
      },
      () => live && setApps({}),
    )
    fetch('/api/account/messages?limit=100', { credentials: 'same-origin' })
      .then((r) => (r.ok ? r.json() : null))
      .then((d: { items: { sender: string | null }[] } | null) => {
        if (!live || !d) return
        const c: Record<string, number> = {}
        for (const s of SITES) c[s.key] = d.items.filter((m) => m.sender === SENDER[s.key]).length
        setMsgs(c)
      })
      .catch(() => {})
    const sync = () => {
      setOff(promptOff())
      setWaiting(readPending().length)
    }
    window.addEventListener(PENDING_EVENT, sync)
    return () => {
      live = false
      window.removeEventListener(PENDING_EVENT, sync)
    }
  }, [])

  return (
    <div className="mt-6 border-t border-[#eeeeee] pt-5">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-[15px] font-bold text-[#272727]">알바·채용 사이트</h3>
        <span className="inline-flex h-6 items-center rounded-full border border-[#272727] bg-white px-2.5 text-xs font-medium text-[#272727]">직접 기록</span>
      </div>
      <p className="mt-1 text-sm leading-6 text-[#666] break-keep">
        당근·알바천국·알바몬은 바깥 서비스와 자동으로 이어 주는 기능(API)이 없고, 당근 약관은 프로그램으로 내역·채팅을 가져오는 것을 금지해요.
        그래서 <b className="font-medium text-[#272727]">지원하고 돌아오면 묻기</b>와 <b className="font-medium text-[#272727]">받은 연락 붙여넣기</b>로 기록해요.
        다른 사이트 비밀번호는 받지 않아요.
      </p>

      <ul className="mt-3 divide-y divide-[#eeeeee] rounded-lg border border-[#eeeeee]">
        {SITES.map((s) => (
          <li key={s.key} className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3">
            <span className="min-w-[72px] text-sm font-medium text-[#272727]">{s.name}</span>
            <span className="text-[13px] text-[#666]">
              {apps == null ? '세는 중…' : `기록된 지원 ${apps[s.key] ?? 0}건`} · 메시지 {msgs[s.key] ?? 0}건
            </span>
            <span className="ml-auto flex flex-wrap gap-2">
              {s.history && (
                <a href={s.history} target="_blank" rel="noopener noreferrer" className="h-8 rounded-lg border border-[#d8d8d8] px-3 text-[13px] leading-8 text-[#272727]">
                  {s.name} 지원 내역 ↗
                </a>
              )}
              <button type="button" onClick={() => navigate('/me?tab=inbox')} className="h-8 rounded-lg border border-[#d8d8d8] px-3 text-[13px] text-[#272727]">
                받은 연락 붙여넣기
              </button>
            </span>
          </li>
        ))}
      </ul>

      <label className="mt-3 flex items-center gap-3 text-sm text-[#272727]">
        <button
          type="button"
          role="switch"
          aria-checked={!off}
          aria-label="원문에서 지원하고 돌아오면 묻기"
          onClick={() => setPromptOff(!off)}
          className={`relative h-6 w-11 shrink-0 rounded-full transition ${!off ? 'bg-(--color-navy)' : 'bg-[#cfcfcf]'}`}
        >
          <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow left-0.5 transition-[translate] ${!off ? 'translate-x-5' : 'translate-x-0'}`} />
        </button>
        <span>
          원문에서 지원하고 돌아오면 "지원하셨나요?" 묻기 {off ? '— 꺼짐' : '— 켜짐'}
          {waiting > 0 && <span className="text-[#666]"> · 답하지 않은 공고 {waiting}건(지원 기록 탭 위에 있어요)</span>}
        </span>
      </label>
    </div>
  )
}
