import { useEffect, useMemo, useRef, useState } from 'react'
import { getJson } from '../../../api/client'
import { findJobs, letterText, prompts, readLetter, sources, type Letter, type LetterCatalog, type LetterJob } from '../utils/letters'
import type { Book, Sheet } from '../hooks/useLetterBook'
import { charCount, SECTION_LABEL, splitBlocks, type Sections } from '../utils/sections'
import { pillFill, pillLine, mutedLink } from './styles'
import './letterStudio.css'


function download(letter: Letter, draft: boolean) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([draft ? JSON.stringify(letter, null, 2) : letterText(letter)],
    { type: draft ? 'application/json' : 'text/plain;charset=utf-8' }))
  link.download = draft ? '자기소개서-초안.json' : '자기소개서.txt'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}

export function LetterStudio({ sections, book, library, goWrite }: {
  sections: Sections; book: Book; library: boolean; goWrite: () => void
}) {
  const [catalog, setCatalog] = useState<LetterCatalog>()
  const [failed, setFailed] = useState(false)
  const [query, search] = useState('')
  const [limit, show] = useState(10)
  const filter = (value: string) => { search(value); show(10) }
  const [picking, pick] = useState(false)
  const [message, say] = useState('')
  const file = useRef<HTMLInputElement>(null)
  useEffect(() => {
    const ctl = new AbortController()
    getJson<LetterCatalog>('/resume_clinic/letters.json', { signal: ctl.signal })
      .then(data => { if (Array.isArray(data?.jobs)) setCatalog(data); else setFailed(true) })
      .catch(() => { if (!ctl.signal.aborted) setFailed(true) })
    return () => ctl.abort()
  }, [])
  const matches = useMemo(() => findJobs(catalog?.jobs ?? [], query), [catalog, query])
  const { sheet, sheets, open, select, update } = book
  const { letter, job } = sheet
  const choose = (row: LetterJob) => { open(row); pick(false); filter(''); say(''); goWrite() }
  const results = (
    <div className="ls-results">
      <p>{failed ? '공고를 불러오지 못했어요. 직접 입력으로 작성할 수 있어요.' : !catalog ? '공고를 찾고 있어요…' :
        matches.length ? catalog.date + ' 수집 · ' + matches.length.toLocaleString() + '건 중 ' + Math.min(matches.length, limit) + '건 표시' : '일치하는 공고가 없어요. 검색어를 줄이거나 직접 입력하세요.'}</p>
      {matches.slice(0, limit).map(row => (
        <button type="button" key={row.id} onClick={() => choose(row)}>
          <strong>{row.company}</strong><span>{row.title}</span><small>{row.hints.length ? '작성 안내 보기' : '공고 선택'} ›</small>
        </button>
      ))}
      {limit < matches.length && <button type="button" onClick={() => show(n => n+20)}>공고 더보기 ↓</button>}
    </div>
  )
  if (library) return (
    <div className="ls">
      <div className="ls-heading"><div><h3>기업별 서류 안내</h3><p>공고를 선택하면 해당 회사의 자기소개서 작성 화면이 열려요.</p></div>
        <input type="search" aria-label="작성 자료 검색" placeholder="회사명 또는 직무 검색" value={query} onChange={e => filter(e.target.value)} /></div>
      {results}
      <h3 className="mt-8">개발자 지원서 읽어보기</h3>
      <p>과거 공개 사례를 요약했습니다. 실제 제출 문항은 지원 시점의 공고를 확인하세요.</p>
      <div className="ls-sources">{sources.map(([kind, title, summary, url]) =>
        <a key={url} href={url} target="_blank" rel="noopener noreferrer"><small>{kind} ↗</small><strong>{title}</strong><p>{summary}</p></a>)}</div>
    </div>
  )
  return (
    <div className="ls">
      <div className="ls-target">
        <div className="ls-heading">
          <div className="min-w-0"><small>지원 대상</small><h3>{job?.company || letter.name || '어느 회사에 지원하시나요?'}</h3>
            <p>{job?.title || '공고를 고르거나 회사와 직무를 직접 입력하세요.'}</p></div>
          <div className="flex flex-wrap gap-2">
            <button className={pillFill} aria-expanded={picking} onClick={() => pick(!picking)}>{picking ? '검색 닫기' : '공고 찾기'}</button>
            {job && <a href={'/jobs/' + encodeURIComponent(job.id)} className={pillLine} target="_blank" rel="noopener noreferrer">공고 보기 ↗</a>}
          </div>
        </div>
        {picking && <div className="mt-3"><input type="search" autoFocus aria-label="지원 공고 검색" placeholder="회사명 또는 직무 검색" value={query} onChange={e => filter(e.target.value)} />{results}</div>}
        {job && <div className="ls-notice">
          <b>공고 속 서류 안내</b>{job.hints.length ? job.hints.map(h => <div key={h}>{h}</div>) : <div>구체적인 문항을 찾지 못했어요. 공고에서 확인한 질문을 아래에 직접 입력하세요.</div>}
        </div>}
      </div>
      <div className="ls-tools">
        <select value={sheet.id} aria-label="작성 중인 자기소개서" onChange={e => { select(e.target.value); say('') }}>
          {sheets.map((s,i) => <option key={s.id} value={s.id}>{s.dirty ? '● ' : ''}{s.letter.name || '직접 작성 ' + (i + 1)}</option>)}
        </select>
        <button className={mutedLink} onClick={() => { open(); say('') }}>+ 새 글</button>
        <button className={mutedLink} onClick={() => file.current?.click()}>초안 열기</button>
        <input type="file" accept=".json" hidden ref={file} onChange={async e => {
          const selected = e.target.files?.[0]
          e.target.value = ''
          if (!selected) return
          try {
            if (selected.size > 1000000) throw new Error()
            open(undefined, readLetter(await selected.text()))
            say('새 글로 열었어요.')
          } catch { say('여기서 내보낸 자기소개서 초안 파일(.json)을 선택하세요.') }
        }} />
        <button className={pillLine} onClick={() => { download(letter,true); update(letter,false); say('초안 파일을 내려받았어요.') }}>초안 파일 저장</button>
        <button className={pillFill} disabled={!letter.answers.some(a => a.body.trim())} onClick={() => download(letter,false)}>TXT 내보내기</button>
      </div>
      <p role="status">{message || '작성한 글은 이 화면에서만 유지됩니다. 나가기 전에 초안 파일을 저장하세요.'}</p>
      <LetterEditor key={sheet.id} sections={sections} sheet={sheet} edit={next => { say(''); update(next) }} />
    </div>
  )
}

function LetterEditor({ sections, sheet, edit }: { sections: Sections; sheet: Sheet; edit: (letter: Letter) => void }) {
  const { letter, job } = sheet
  const [index, setIndex] = useState(0)
  const [preview, showPreview] = useState(false)
  const [part, setPart] = useState<'career' | 'project'>('career')
  const [copied, setCopied] = useState('')
  const field = useRef<HTMLTextAreaElement>(null)
  const answer = letter.answers[index]
  const count = charCount(answer.body)
  const over = Number(answer.limit) > 0 && count > Number(answer.limit)
  const written = letter.answers.filter(a => a.body.trim()).length
  const change = (patch: Partial<typeof answer>) => {
    setCopied('')
    edit({ ...letter, answers: letter.answers.map((a,i) => i === index ? { ...a, ...patch } : a) })
  }
  const insert = (line: string) => {
    const input = field.current
    if (!input) return
    const from = input.selectionStart
    const prefix = answer.body.slice(0, from)
    const addition = (prefix && !prefix.endsWith('\n') ? '\n' : '') + line
    change({ body: prefix + addition + answer.body.slice(input.selectionEnd) })
    requestAnimationFrame(() => { input.focus(); input.setSelectionRange(from + addition.length, from + addition.length) })
  }
  const lines = splitBlocks(sections[part])
  return (
    <div className="ls-grid">
      <nav aria-label="자기소개서 구성">
        <div className="ls-progress"><b>작성 항목</b><span>{written} / {prompts.length}</span></div>
        <div className="ls-meter"><i style={{ width: written / prompts.length * 100 + '%' }} /></div>
        <div className="ls-steps">{prompts.map(([label],i) =>
          <button key={label} aria-pressed={!preview && i === index} onClick={() => { setIndex(i); showPreview(false); setCopied('') }}>
            <span>{letter.answers[i].body.trim() ? '✓' : '0' + (i+1)}</span>{label}
          </button>)}
          <button aria-pressed={preview} onClick={() => showPreview(true)}>전체 미리보기</button>
        </div>
      </nav>
      <section className="ls-paper">
        {preview ? <><h3>제출용 미리보기</h3><p>작성한 항목만 TXT 파일에 포함됩니다.</p>
          <div className="mt-5 whitespace-pre-wrap leading-8">{written ? letterText(letter) : '아직 작성한 답변이 없어요.'}</div>
          <button className={pillLine + ' mt-6'} onClick={() => showPreview(false)}>작성으로 돌아가기</button></> :
        <>
          {!job && <label>회사 · 직무<input value={letter.name} placeholder="예) 지원 회사 · 백엔드 개발자" onChange={e => edit({ ...letter, name: e.target.value })} /></label>}
          <div className="ls-heading"><h3>{prompts[index][0]}</h3><small>{answer.question === prompts[index][1] ? '연습용 질문' : '직접 입력한 문항'}</small></div>
          <label>문항<textarea rows={2} value={answer.question} onChange={e => change({ question: e.target.value })} /></label>
          {job?.hints.map((hint,i) => <button key={hint} className={mutedLink} onClick={() => change({question:hint})}>공고 안내 {i+1}번을 문항에 넣기</button>)}
          <p className="ls-tip">{prompts[index][2]}</p>
          <label>내 답변<textarea ref={field} rows={10} value={answer.body} placeholder="내가 직접 한 일부터 적어보세요. 오른쪽 또는 아래의 이력서 문장을 가져올 수 있어요." onChange={e => change({ body: e.target.value })} /></label>
          <div className="ls-counter"><span className={over ? 'text-red-700' : ''}>{count}자 {over && '· ' + (count-Number(answer.limit)) + '자 초과'}</span>
            <label>글자 제한 <input inputMode="numeric" placeholder="없음" value={answer.limit} onChange={e => change({ limit: e.target.value.replace(/\D/g,'').slice(0,5) })} /></label></div>
          <div className="ls-heading">
            <button className={pillLine} disabled={!answer.body} onClick={async () => {
              try { await navigator.clipboard.writeText(answer.body); setCopied('복사했어요') }
              catch { field.current?.select(); setCopied('선택한 글을 복사하세요') }
            }}>{copied || '답변 복사'}</button>
            <button className={pillFill} onClick={() => { if (index === prompts.length - 1) showPreview(true); else setIndex(index+1); setCopied('') }}>{index === prompts.length-1 ? '전체 미리보기' : '다음 항목 →'}</button>
          </div>
        </>}
      </section>
      <aside>
        <h3>내 이력서에서 가져오기</h3>
        <p>{preview ? '작성 화면에서 문장을 추가할 수 있어요.' : '문장을 누르면 답변에 들어갑니다.'}</p>
        <div className="ls-switch">{(['career','project'] as const).map(k =>
          <button key={k} aria-pressed={part === k} onClick={() => setPart(k)}>{SECTION_LABEL[k]}</button>)}</div>
        <div className="ls-lines">
          {lines.map(line => <button disabled={preview} key={line.start} onClick={() => insert(line.text.replace(/^[-•]\s*/, ''))}>{line.text}</button>)}
          {!lines.length && <p>이력서에 등록된 {SECTION_LABEL[part]} 내용이 없어요.</p>}
        </div>
      </aside>
    </div>
  )
}
