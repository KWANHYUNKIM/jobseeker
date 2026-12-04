import { useEffect, useState, type FormEvent } from 'react'
import { accountApi, AccountError, KIND_LABEL, STAGE_LABEL, STAGES, type Kind, type Resume, type Stage } from '../api'
import { today } from '../utils/my'

const field = 'mt-1 h-9 w-full rounded-lg border border-[#d8d8d8] bg-white px-2 text-sm text-[#272727]'
const lbl = 'block text-sm text-[#272727]'
const req = <span className="text-[#c0392b]" aria-hidden> *</span>
const failText = (e: unknown) => ((e as AccountError).status === 0 ? (e as AccountError).message : '저장하지 못했어요. 잠시 후 다시 시도해 주세요.')

/** 지원 추가 — 목록 맨 위에 펼친다. 필수 2개 + 지원일, 나머지는 '더 보기'. 접어도 입력값은 남는다(hidden). */
export function AddApplicationForm({ open, resumes, onClose, reload }: { open: boolean; resumes: Resume[]; onClose: () => void; reload: () => Promise<void> }) {
  const empty = { ref_kind: 'manual' as Kind, ref_id: '', title: '', company: '', url: '', resume: '', applied_on: today(), stage: 'applied' as Stage }
  const [v, setV] = useState(empty)
  const [link, setLink] = useState('')
  const [found, setFound] = useState('')
  // 링크를 붙여 넣으면 모아 둔 공고에서 찾아 채운다(당근 지원 화면 주소 …/apply 도 된다) — 서버 matcher 를 그대로 쓴다.
  useEffect(() => {
    if (!/^https?:\/\//.test(link.trim())) return
    const id = window.setTimeout(() => {
      fetch('/api/account/messages/preview', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: link.trim() }),
      })
        .then((r) => (r.ok ? r.json() : null))
        .then((g: { site: string | null; post: { id: string; title: string; url: string | null; sido?: string; sigungu?: string } | null } | null) => {
          if (g?.post) {
            setV((cur) => ({ ...cur, ref_kind: 'alba', ref_id: g.post!.id, title: g.post!.title, company: cur.company || [g.post!.sido, g.post!.sigungu].filter(Boolean).join(' '), url: g.post!.url ?? link.trim() }))
            setFound(`${g.site ?? '원문'} 공고 '${g.post.title}'을(를) 찾아 채웠어요.`)
          } else {
            setV((cur) => ({ ...cur, url: link.trim() }))
            setFound(g?.site ? `${g.site} 링크예요. 모아 둔 공고에는 없어 이름은 직접 적어 주세요.` : '모아 둔 공고에서 찾지 못했어요. 직접 적어 주세요.')
          }
        })
        .catch(() => setFound(''))
    }, 400)
    return () => window.clearTimeout(id)
  }, [link])
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    try {
      await accountApi.addApplication({
        ref_kind: v.ref_kind,
        ref_id: v.ref_id || null,
        title: v.title.trim(),
        company: v.company.trim() || null,
        url: v.url.trim() || null,
        resume_id: v.resume ? Number(v.resume) : null,
        applied_on: v.applied_on,
        stage: v.stage,
      })
      setV(empty)
      setLink('')
      setFound('')
      setErr('')
      await reload()
      onClose()
    } catch (e2) {
      setErr(failText(e2))
    } finally {
      setBusy(false)
    }
  }
  return (
    <form onSubmit={submit} hidden={!open} className="border-b border-[#eee] py-4">
      <label className={`${lbl} mb-3`}>
        링크로 채우기
        <input
          className={field}
          placeholder="당근·알바천국·알바몬 공고나 지원 화면 주소를 붙여 넣으세요"
          value={link}
          onChange={(e) => setLink(e.target.value)}
        />
        {found && <span className="mt-1 block text-sm text-[#666]">{found}</span>}
      </label>
      <div className="grid gap-3 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_160px]">
        <label className={lbl}>
          공고 이름{req}
          <input className={field} value={v.title} onChange={(e) => setV({ ...v, title: e.target.value })} required aria-required />
        </label>
        <label className={lbl}>
          회사 또는 주최{req}
          <input className={field} value={v.company} onChange={(e) => setV({ ...v, company: e.target.value })} required aria-required />
        </label>
        <label className={lbl}>
          지원일
          <input className={field} type="date" value={v.applied_on} onChange={(e) => setV({ ...v, applied_on: e.target.value })} />
        </label>
      </div>
      <details className="mt-3">
        <summary className="cursor-pointer text-sm text-[#666]">더 보기</summary>
        <div className="mt-2 grid gap-3 sm:grid-cols-4">
          <label className={lbl}>
            종류
            <select className={field} value={v.ref_kind} onChange={(e) => setV({ ...v, ref_kind: e.target.value as Kind })}>
              {(Object.keys(KIND_LABEL) as Kind[]).map((k) => (
                <option key={k} value={k}>
                  {KIND_LABEL[k]}
                </option>
              ))}
            </select>
          </label>
          <label className={lbl}>
            공고 링크
            <input className={field} placeholder="https://" value={v.url} onChange={(e) => setV({ ...v, url: e.target.value })} />
          </label>
          <label className={lbl}>
            이력서
            <select className={field} value={v.resume} onChange={(e) => setV({ ...v, resume: e.target.value })}>
              <option value="">이력서 미지정</option>
              {resumes.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.title}
                </option>
              ))}
            </select>
          </label>
          <label className={lbl}>
            현재 단계
            <select className={field} value={v.stage} onChange={(e) => setV({ ...v, stage: e.target.value as Stage })}>
              {STAGES.map((s) => (
                <option key={s} value={s}>
                  {STAGE_LABEL[s]}
                </option>
              ))}
            </select>
          </label>
        </div>
      </details>
      <div className="mt-3 flex gap-2">
        <button type="submit" disabled={busy} className="h-9 rounded-[18px] bg-(--color-navy) px-4 text-sm font-medium text-white disabled:opacity-40">
          {busy ? '저장 중…' : '저장'}
        </button>
        <button type="button" onClick={onClose} className="h-9 rounded-[18px] border border-[#d8d8d8] px-4 text-sm text-[#272727]">
          취소
        </button>
      </div>
      {err && (
        <p role="alert" className="mt-2 text-sm text-[#c0392b]">
          {err}
        </p>
      )}
    </form>
  )
}

/** 내 이력서 — 목록 + `+ 이력서 추가`(그 자리에 펼침). 파일은 받지 않고 이름·링크·바꾼 점만. */
export function ResumeSection({ resumes, open, setOpen, reload }: { resumes: Resume[]; open: boolean; setOpen: (v: boolean) => void; reload: () => Promise<void> }) {
  const [v, setV] = useState({ title: '', url: '', note: '' })
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    try {
      await accountApi.addResume({ title: v.title.trim(), url: v.url.trim() || null, note: v.note.trim() || null })
      setV({ title: '', url: '', note: '' })
      setErr('')
      await reload()
      setOpen(false)
    } catch (e2) {
      setErr(failText(e2))
    } finally {
      setBusy(false)
    }
  }
  const remove = async (r: Resume) => {
    if (!window.confirm(`'${r.title}' 이력서를 삭제할까요? 이 이력서로 낸 지원은 '이력서 미지정'이 돼요.`)) return
    try {
      await accountApi.deleteResume(r.id)
      await reload()
    } catch {
      setErr('삭제하지 못했어요. 다시 시도해 주세요.')
    }
  }
  return (
    <section id="my-resumes">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-base font-bold text-[#272727]">내 이력서</h2>
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="h-9 shrink-0 rounded-[18px] border border-[#d8d8d8] px-3 text-sm text-[#272727]">
          + 이력서 추가
        </button>
      </div>
      <form onSubmit={submit} hidden={!open} className="mt-3 space-y-3 border-l-2 border-(--color-navy) pl-4">
        <label className={lbl}>
          이력서 이름{req}
          <input className={field} placeholder="백엔드 v3" value={v.title} onChange={(e) => setV({ ...v, title: e.target.value })} required aria-required maxLength={80} />
        </label>
        <label className={lbl}>
          링크
          <input className={field} placeholder="노션·드라이브 주소" value={v.url} onChange={(e) => setV({ ...v, url: e.target.value })} />
        </label>
        <label className={lbl}>
          바꾼 점
          <input className={field} placeholder="프로젝트 강조" value={v.note} onChange={(e) => setV({ ...v, note: e.target.value })} />
        </label>
        <div className="flex gap-2">
          <button type="submit" disabled={busy} className="h-9 rounded-[18px] bg-(--color-navy) px-4 text-sm font-medium text-white disabled:opacity-40">
            {busy ? '저장 중…' : '저장'}
          </button>
          <button type="button" onClick={() => setOpen(false)} className="h-9 rounded-[18px] border border-[#d8d8d8] px-4 text-sm text-[#272727]">
            취소
          </button>
        </div>
      </form>
      {resumes.length > 0 && (
        <ul className="mt-2 divide-y divide-[#eee]">
          {resumes.map((r) => (
            <li key={r.id} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 py-3">
              <span className="min-w-0">
                <span className="block truncate text-base font-medium text-[#272727]">
                  {r.url ? (
                    <a href={r.url} target="_blank" rel="noopener noreferrer" className="hover:underline">
                      {r.title}
                    </a>
                  ) : (
                    r.title
                  )}
                </span>
                {r.note && <span className="block truncate text-sm text-[#666]">{r.note}</span>}
              </span>
              <button type="button" onClick={() => void remove(r)} className="text-sm text-[#c0392b] underline-offset-2 hover:underline">
                삭제
              </button>
            </li>
          ))}
        </ul>
      )}
      {err && (
        <p role="alert" className="mt-2 text-sm text-[#c0392b]">
          {err}
        </p>
      )}
    </section>
  )
}
