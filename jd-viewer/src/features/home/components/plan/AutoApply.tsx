import { useState } from 'react'
import { accountApi, type AutoGroup, type AutoJob, type AutoOverview, type AutoSettings } from '../../../account/api'
import { AUTO_EVENT, useAutoApply } from '../../../account/hooks/useAutoApply'

const RISK: Record<string, { text: string; cls: string }> = {
  low: { text: '위험 낮음', cls: 'bg-[#eaf7f0] text-[#0f7b4a]' },
  mid: { text: '위험 중간', cls: 'bg-[#fff7ed] text-[#9a3a06]' },
  high: { text: '위험 높음', cls: 'bg-(--color-accent-weak) text-(--color-accent)' },
}
const STATUS: Record<AutoJob['status'], { text: string; cls: string }> = {
  submitted: { text: '제출 완료', cls: 'bg-[#eaf7f0] text-[#0f7b4a]' },
  running: { text: '제출 중', cls: 'bg-[#f1f0f8] text-(--color-navy)' },
  queued: { text: '준비됨', cls: 'bg-[#f1f3f5] text-[#666]' },
  needs_answer: { text: '확인 대기', cls: 'bg-[#fff7ed] text-[#9a3a06]' },
  needs_human: { text: '사람 필요', cls: 'bg-(--color-accent-weak) text-(--color-accent)' },
  failed: { text: '실패', cls: 'bg-(--color-accent-weak) text-(--color-accent)' },
  cancelled: { text: '뺌', cls: 'bg-[#f1f3f5] text-[#999]' },
}
const ONLINE_MS = 3 * 60_000

/** ⑤ 자동 지원 — 내 PC 지원 도우미·사이트별 켜기·모드와 조건·대기열과 기록. 홈 플랜과 내 정보 › 자동 지원 탭이 같이 쓴다. */
export function AutoApplySection({ heading = true }: { heading?: boolean }) {
  const { data, error, act } = useAutoApply()
  if (!data) return <p className="pt-9 text-sm text-[#666]">{error ? `자동 지원 정보를 불러오지 못했어요 — ${error}` : '자동 지원 정보를 불러오는 중…'}</p>
  return (
    <section id="plan-auto" aria-label="자동 지원" className="scroll-mt-28 pt-9">
      {heading && (
        <>
          <h2 className="pl-[10px] text-[19px] sm:text-[22px] font-bold leading-8 tracking-[-0.22px] text-[#272727]">
            <span aria-hidden className="mr-2 inline-grid h-[22px] min-w-[22px] place-items-center rounded-full bg-[#272727] px-1 align-[3px] text-xs font-bold text-white">⑤</span>
            자동 지원
          </h2>
          <p className="mt-0.5 pl-[10px] text-sm sm:text-base leading-6 text-[#666]">
            내 PC의 지원 도우미가 도우미 전용 Chrome으로 대신 채우고 제출해요. 비밀번호·연락처·이력서 파일은 서버에 저장하지 않아요.
          </p>
        </>
      )}
      <div className="mt-4 grid gap-2.5 lg:grid-cols-[1.05fr_1fr]">
        <Settings data={data} act={act} />
        <Queue data={data} act={act} />
      </div>
    </section>
  )
}

type Act = (fn: () => Promise<unknown>) => Promise<string>

function Settings({ data, act }: { data: AutoOverview; act: Act }) {
  const [msg, setMsg] = useState('')
  const [token, setToken] = useState<string | null>(null)
  const [now] = useState(() => Date.now())
  const s = data.settings
  const save = async (next: Partial<AutoSettings>) => setMsg(await act(() => accountApi.saveAutoSettings({ ...s, ...next })))
  const toggle = (g: AutoGroup, risk: string) => {
    const on = !s.sites[g]
    if (on && risk === 'high' && !window.confirm('원티드는 약관이 봇 로그인·매크로를 금지해요. 계정이 정지될 수 있어요. 그래도 켤까요?')) return
    void save({ sites: { ...s.sites, [g]: on } })
  }
  const online = data.agents.find((a) => a.last_seen_at && now - Date.parse(a.last_seen_at) < ONLINE_MS)
  const addAgent = async () => {
    try {
      const r = await accountApi.autoAddAgent('내 PC')
      setToken(r.token)
      window.dispatchEvent(new Event(AUTO_EVENT))
    } catch (e) {
      setMsg(e instanceof Error ? e.message : '토큰을 만들지 못했어요')
    }
  }
  const num = 'h-7 w-14 rounded-md border border-(--color-border) px-1.5 text-center text-[12.5px]'

  return (
    <div className="min-w-0 rounded-xl border border-(--color-border) bg-white px-[18px] py-4">
      <div className={`mb-3 flex flex-wrap items-center gap-2.5 rounded-[10px] px-3.5 py-3 text-[13px] ${online ? 'bg-[#eaf7f0]' : 'bg-[#f1f3f5]'}`}>
        <span className={`h-[9px] w-[9px] flex-none rounded-full ${online ? 'bg-[#0f7b4a]' : 'bg-[#bbb]'}`} />
        <span className="min-w-0 flex-1">
          {online ? (
            <>
              <b>내 PC 지원 도우미 연결됨</b> · {online.name}
            </>
          ) : (
            <>
              <b>지원 도우미가 꺼져 있어요</b> — 켜야 대기열이 움직여요
            </>
          )}
        </span>
        <button type="button" onClick={() => void addAgent()} className="h-7 rounded-2xl border border-(--color-navy) px-2.5 text-xs font-medium text-(--color-navy)">
          {data.agents.length ? '새 토큰' : '도우미 연결'}
        </button>
      </div>
      {token && (
        <div className="mb-3 rounded-lg border border-dashed border-(--color-navy) p-3 text-[12.5px] leading-relaxed">
          <b>이 토큰은 지금 한 번만 보여요.</b> apply-agent/config.json 의 token 에 넣고 실행하세요.
          <code className="mt-1 block break-all rounded bg-[#f7f7f7] px-2 py-1.5 font-mono text-xs">{token}</code>
          <code className="mt-1 block rounded bg-[#f7f7f7] px-2 py-1.5 font-mono text-xs">cd jobseeker\apply-agent &amp;&amp; python -m apply_agent run</code>
          <span className="text-[#666]">사람인·잡코리아·Gmail은 처음에 python -m apply_agent login saramin 처럼 한 번 로그인해 두세요.</span>
        </div>
      )}
      <b className="text-sm">사이트별 자동 지원</b>
      {data.sites.map((x) => (
        <div key={x.group} className="grid grid-cols-[minmax(0,1fr)_auto_auto] items-center gap-2.5 border-t border-(--color-border-soft) py-2.5 first-of-type:border-t-0">
          <span className="min-w-0">
            <span className="block text-sm font-semibold">{x.label}</span>
            <span className="block text-xs text-[#999]">{x.how}</span>
          </span>
          <span className={`whitespace-nowrap rounded-[11px] px-2 text-xs font-medium leading-[22px] ${RISK[x.risk].cls}`}>{RISK[x.risk].text}</span>
          <button
            type="button"
            role="switch"
            aria-checked={s.sites[x.group]}
            aria-label={`${x.label} 자동 지원`}
            onClick={() => toggle(x.group, x.risk)}
            className={`relative h-[22px] w-[38px] flex-none rounded-full transition ${s.sites[x.group] ? 'bg-(--color-navy)' : 'bg-[#d8d8d8]'}`}
          >
            <span className={`absolute top-[3px] h-4 w-4 rounded-full bg-white transition-all ${s.sites[x.group] ? 'left-[19px]' : 'left-[3px]'}`} />
          </button>
        </div>
      ))}
      <div className="mt-3 flex flex-col gap-2">
        {(['confirm', 'auto'] as const).map((m) => (
          <label key={m} className={`flex cursor-pointer gap-2 rounded-[10px] border px-3 py-2.5 text-[13px] ${s.mode === m ? 'border-(--color-navy) bg-[#f1f0f8]' : 'border-(--color-border)'}`}>
            <input type="radio" name="auto-mode" checked={s.mode === m} onChange={() => void save({ mode: m })} className="mt-[3px]" />
            <span>
              <b>{m === 'confirm' ? '내가 고른 공고만' : '조건 맞으면 바로 제출'}</b>
              <small className="block text-xs text-[#666]">
                {m === 'confirm'
                  ? "지원 준비 칸에서 '자동으로 내기'를 누른 공고만 내요."
                  : '아래 조건에 모두 맞는 지원 큐의 공고를 도우미가 알아서 내요. 처음 보는 문항이 있으면 멈추고 물어요.'}
              </small>
              {m === 'auto' && (
                <span className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[12.5px] text-[#666]">
                  판정
                  <select value={s.min_band} onChange={(e) => void save({ min_band: e.target.value as AutoSettings['min_band'] })} className="h-7 rounded-md border border-(--color-border) px-1 text-[12.5px] text-[#272727]">
                    <option value="high">유력만</option>
                    <option value="mid">보통 이상</option>
                  </select>
                  · 하루 최대
                  <input type="number" min={1} max={30} defaultValue={s.daily_max} onBlur={(e) => void save({ daily_max: Number(e.target.value) })} className={num} />건 · 같은 회사
                  <input type="number" min={0} max={365} defaultValue={s.company_gap_days} onBlur={(e) => void save({ company_gap_days: Number(e.target.value) })} className={num} />일에 1번 · 시간
                  <input type="number" min={0} max={23} defaultValue={s.hour_from} onBlur={(e) => void save({ hour_from: Number(e.target.value) })} className={num} />–
                  <input type="number" min={1} max={24} defaultValue={s.hour_to} onBlur={(e) => void save({ hour_to: Number(e.target.value) })} className={num} />시
                </span>
              )}
            </span>
          </label>
        ))}
      </div>
      <label className="mt-3 flex items-center gap-2 text-[13px]">
        <input type="checkbox" checked={s.paused} onChange={(e) => void save({ paused: e.target.checked })} />
        <b>모두 멈춤</b> <span className="text-[#666]">— 켜 두면 도우미가 아무것도 내지 않아요</span>
      </label>
      {msg && <p className="mt-2 text-xs text-[#c0392b]" role="status">{msg}</p>}
    </div>
  )
}

function Queue({ data, act }: { data: AutoOverview; act: Act }) {
  const [msg, setMsg] = useState('')
  const [open, setOpen] = useState(false)
  const jobs = data.jobs.filter((j) => j.status !== 'cancelled').slice(0, 12)
  const run = async (fn: () => Promise<unknown>) => setMsg(await act(fn))
  return (
    <div className="min-w-0 rounded-xl border border-(--color-border) bg-white px-[18px] py-4">
      <b className="text-sm">
        대기열 · 기록 <span className="font-normal text-[#666]">· 오늘 제출 {data.today.submitted}건 / 최대 {data.settings.daily_max}건</span>
      </b>
      {jobs.length === 0 && <p className="py-6 text-center text-[13px] text-[#666]">아직 자동으로 낸 공고가 없어요. 지원 준비 칸에서 '자동으로 내기'를 눌러 보세요.</p>}
      {jobs.map((j) => (
        <Row key={j.id} j={j} run={run} />
      ))}
      {msg && <p className="mt-2 text-xs text-[#c0392b]" role="status">{msg}</p>}
      <p className="mt-3 text-xs leading-relaxed text-[#666]">
        제출마다 공고·채운 칸 이름·제출 화면 문구를 기록으로 남겨요(화면 사진은 내 PC의 apply-agent/receipts 에). 같은 공고에 두 번 내지 않아요.
      </p>
      {data.answers.length > 0 && (
        <div className="mt-2 border-t border-(--color-border-soft) pt-2">
          <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open} className="text-xs font-bold text-(--color-navy)">
            저장한 문항 답 {data.answers.length}개 {open ? '▴' : '▾'}
          </button>
          {open && (
            <ul className="mt-1.5 space-y-1">
              {data.answers.map((a) => (
                <li key={a.q_key} className="flex items-start gap-2 text-xs">
                  <span className="min-w-0 flex-1">
                    <span className="text-[#666]">{a.label}</span> → <b>{a.answer.slice(0, 80)}</b>
                  </span>
                  <button type="button" onClick={() => void run(() => accountApi.autoForgetAnswer(a.q_key))} className="text-[#999] underline">
                    지우기
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}

function Row({ j, run }: { j: AutoJob; run: (fn: () => Promise<unknown>) => Promise<void> }) {
  const [vals, setVals] = useState<Record<string, string>>({})
  const st = STATUS[j.status]
  const sub =
    j.status === 'submitted' ? `${j.adapter} · ${j.receipt?.confirm ?? '접수됨'}` :
    j.status === 'needs_human' || j.status === 'failed' ? j.error ?? '' :
    j.status === 'needs_answer' ? `처음 보는 문항 ${j.question?.length ?? 0}개` :
    `${j.adapter}${j.source === 'auto' ? ' · 조건 맞아 자동으로 넣음' : ''}${j.submit ? '' : ' · 채워만 두기'}`
  return (
    <div className="border-t border-(--color-border-soft) py-2.5 text-[13px] first-of-type:border-t-0">
      <div className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-2.5">
        <span className={`whitespace-nowrap rounded-md px-2 py-0.5 text-xs font-bold ${st.cls}`}>{st.text}</span>
        <span className="min-w-0">
          <span className="block truncate">{j.company ? `${j.company} · ` : ''}{j.title}</span>
          <small className="block truncate text-xs text-[#999]">{sub}</small>
        </span>
        {(j.status === 'queued' || j.status === 'needs_answer') && (
          <button type="button" onClick={() => void run(() => accountApi.autoCancel(j.id))} className="h-7 rounded-2xl border border-[#dcdcdc] px-2.5 text-xs text-[#666]">빼기</button>
        )}
        {(j.status === 'needs_human' || j.status === 'failed') && (
          <button type="button" onClick={() => void run(() => accountApi.autoResume(j.id))} className="h-7 rounded-2xl bg-(--color-navy) px-2.5 text-xs font-medium text-white">
            {j.status === 'failed' ? '다시 하기' : '이어서 하기'}
          </button>
        )}
      </div>
      {j.status === 'needs_answer' && j.question && (
        <div className="mt-2 space-y-1.5 rounded-lg bg-(--color-band) p-2.5">
          {j.question.map((q) => (
            <label key={q.key} className="block text-xs">
              <span className="text-[#444]">{q.label}</span>
              {q.options.length > 0 ? (
                <select value={vals[q.key] ?? ''} onChange={(e) => setVals((v) => ({ ...v, [q.key]: e.target.value }))} className="mt-1 h-8 w-full rounded-md border border-(--color-border) bg-white px-1.5 text-[13px]">
                  <option value="">고르세요</option>
                  {q.options.filter((o) => o && !/^select/i.test(o)).map((o) => (
                    <option key={o}>{o}</option>
                  ))}
                </select>
              ) : (
                <input value={vals[q.key] ?? ''} onChange={(e) => setVals((v) => ({ ...v, [q.key]: e.target.value }))} className="mt-1 h-8 w-full rounded-md border border-(--color-border) bg-white px-2 text-[13px]" />
              )}
            </label>
          ))}
          <p className="text-[11.5px] text-[#666]">답은 저장해 다음 회사의 같은 문항에도 써요. 근로 자격·비자 같은 법적 문항은 사실대로 적어 주세요.</p>
          <button
            type="button"
            disabled={j.question.some((q) => !(vals[q.key] ?? '').trim())}
            onClick={() => void run(() => accountApi.autoAnswer(j.id, j.question!.map((q) => ({ label: q.label, answer: vals[q.key] ?? '' }))))}
            className="h-7 rounded-2xl bg-(--color-navy) px-3 text-xs font-medium text-white disabled:opacity-50"
          >
            답하고 이어서 내기
          </button>
        </div>
      )}
    </div>
  )
}
