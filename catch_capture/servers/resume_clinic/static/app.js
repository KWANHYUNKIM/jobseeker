// 이력서 첨삭 콘솔(8774) — server.py 의 API 를 그대로 그린다. 계산은 서버가 하고, 여기서는 고르고 보여 주기만 한다.
// 시안: IT_Company design/console concept_A(지금 상태·연도판·주간 감사) + concept_C(항목 찾기 3단).
'use strict'

const $ = (s, r = document) => r.querySelector(s)
const $$ = (s, r = document) => [...r.querySelectorAll(s)]
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c])
const n = (v) => (v == null ? '—' : Number(v).toLocaleString('ko-KR'))
const pct = (v) => (v == null ? '—' : (v * 100).toFixed(0) + '%')
const f2 = (v) => (v == null ? '—' : Number(v).toFixed(2))
const hhmm = (iso) => (iso ? String(iso).slice(5, 10) + ' ' + String(iso).slice(11, 16) : '—')
const dur = (s) => (s == null ? '—' : Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'))
const ago = (iso) => {
  if (!iso) return '없음'
  const h = (Date.now() - new Date(iso).getTime()) / 36e5
  if (h < 1) return Math.max(1, Math.round(h * 60)) + '분 전'
  return h < 48 ? Math.round(h) + '시간 전' : Math.round(h / 24) + '일 전'
}

const SRC = { youtube: '유튜브', instagram: '인스타그램' }
const TOPIC = { resume: '이력서', portfolio: '포트폴리오', cover_letter: '자소서', posting: '공고 분석', interview: '면접' }
const ST = { published: ['게시', 'ok'], rejected: ['제외', 'mute'], quarantined: ['격리', 'warn'], shadow: ['그림자', 'info'], removed: ['삭제', 'bad'] }
const AREA = { ok: ['정상', 'ok'], warn: ['확인 필요', 'warn'], bad: ['멈춤', 'bad'], none: ['데이터 없음', 'mute'] }
const STEP = { collect: '수집', rules: '규칙', classify: '직군 분류', judge: '판정 모델', gate: '관문', publish: '게시', edition: '연도판', audit: '감사' }
const RES = {
  pass: ['통과', 'ok'], fail: ['걸림', 'bad'], publish: ['게시', 'ok'], reject: ['제외', 'mute'], quarantine: ['격리', 'warn'],
  shadow: ['그림자', 'info'], carry: ['유지', 'info'], add: ['추가', 'ok'], retire: ['은퇴', 'bad'], correct: ['맞음', 'ok'], wrong: ['틀림', 'bad'],
}
const ED = { new: ['추가', 'ok'], add: ['추가', 'ok'], kept: ['유지', 'info'], carry: ['유지', 'info'], dropped: ['은퇴', 'bad'], retire: ['은퇴', 'bad'] }
const edKind = (s) => ({ new: 'add', add: 'add', kept: 'carry', carry: 'carry', dropped: 'retire', retire: 'retire' })[s] || s
const CODE = {
  'X-DATE': '2026년 이전', 'X-NODATE': '날짜 모름', 'X-SHORT': '2분 미만', 'X-LANG': '한국어 아님', 'X-ACADEMY': '학원·부트캠프',
  'X-AD': '광고·홍보', 'X-NOTDOC': '이력서·포트폴리오 주제 아님', 'X-NOTDEV': '개발 직군 아님', 'X-SELF-DEMO': '자기 포트폴리오 시연',
  'X-OPTOUT': '삭제 요청', 'Q-DISAGREE': '규칙·모델 불일치', 'Q-LLM-FAIL': '모델 판정 실패', 'Q-LOWCONF': '모델 확신 낮음',
  'Q-INJECTION': '지시문 의심', 'Q-PRIVACY': '개인정보 의심', 'Q-HOLD': '멈춤 스위치', 'Q-NO-LLM': '모델 없이 돈 회차',
  'S-GATE': '시험 관문 전', 'PUB-OK': '규칙·모델 일치', 'PUB-SEED': '사람이 고른 시드',
}
const pill = (cls, text) => `<span class="pill ${cls}">${esc(text)}</span>`
const stPill = (s) => pill((ST[s] || ['', 'mute'])[1], (ST[s] || [s || '모름'])[0])
const swc = (src) => `<span class="sw ${src === 'youtube' ? 'yt' : 'ig'}" aria-hidden="true"></span>`
const chan = (it) => (it.channel_kind === 'individual' ? '개인 계정' : it.channel || (it.source === 'instagram' ? '개인 계정' : '채널 모름'))
const ttl = (it) => it.title || (it.takeaway ? '[한 줄] ' + it.takeaway : it.id)   // 인스타는 제목이 없어 한 줄로 대신한다(캡션 원문은 안 씀)
const PROPOSAL = '<span class="tag-proposal" title="4주 회차가 쌓이면 다시 정하는 값">제안값</span>'

async function api(path, body) {
  const r = await fetch(path, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {})
  let j = null
  try { j = await r.json() } catch { j = null }
  if (!r.ok) throw new Error((j && j.error) || `${path} → HTTP ${r.status}`)
  return j
}
const failHTML = (e) => `<div class="err">불러오지 못했어요 — ${esc(e && e.message ? e.message : e)}</div>`

// ── 상태 ─────────────────────────────────────────────────────────────
const D = { status: null, funnel: null, alerts: null, items: null, dist: null, edition: null, eval: null, sample: null, asum: null }
const ERR = {}
const itemCache = new Map()
let tab = 'ov'
const IT = { queue: null, picked: null, q: '', src: '' }
const AU = { cur: 0, local: {}, extra: [] }
let year = new Date().getFullYear()

async function loadAll() {
  $('#refresh').disabled = true
  itemCache.clear()
  const jobs = {
    status: '/api/status', funnel: '/api/funnel?days=7', alerts: '/api/alerts', items: '/api/items?limit=5000',
    dist: '/api/distribution', eval: '/api/eval', sample: '/api/audit/sample?n=30', asum: '/api/audit/summary',
  }
  const keys = Object.keys(jobs)
  const res = await Promise.allSettled(keys.map((k) => api(jobs[k])))
  keys.forEach((k, i) => { if (res[i].status === 'fulfilled') { D[k] = res[i].value; delete ERR[k] } else { D[k] = null; ERR[k] = res[i].reason } })
  if (D.status && D.status.now) year = Number(String(D.status.now).slice(0, 4))
  try { D.edition = await api('/api/edition?year=' + year); delete ERR.edition } catch (e) { D.edition = null; ERR.edition = e }
  $('#refresh').disabled = false
  renderAll()
}

function renderAll() {
  const safe = (fn) => { try { fn() } catch (e) { console.error(e) } }
  ;[renderTop, renderBand, renderHealth, renderTiles, renderAlerts, renderFunnel, renderDist, renderEdition, renderAudit, renderRail, renderList, renderWhy].forEach(safe)
}

// ── 위 · 멈춤 스위치 ────────────────────────────────────────────────
function renderTop() {
  const S = D.status
  $('#ed-tab').textContent = `${year}년판`
  if (!S) { $('#asof').innerHTML = ERR.status ? `<span style="color:var(--bad)">상태를 못 읽음</span>` : ''; $('#hold').innerHTML = ''; return }
  const v = S.versions || {}
  $('#asof').innerHTML = `기준 ${hhmm(S.now)} · 모델 ${esc(v.model)} · 프롬프트 ${esc(v.prompt_ver)}${v.digest ? ` <code>${esc(String(v.digest).slice(0, 8))}</code>` : ''}` +
    `<br>공개 ${n(S.totals.published)}편 · ${year}판 집계 ${esc(S.window_from)}부터`
  const h = $('#hold')
  h.className = 'hold' + (S.hold ? ' on' : '')
  h.innerHTML = `<div><b>${S.hold ? 'HOLD 켜짐 — 게시 멈춤' : '자동 게시 켜짐'}</b><div class="state">${S.hold ? '새 카드는 격리로만 쌓임 · ' + hhmm(S.hold_since) + '부터' : '멈춤 스위치(HOLD) 꺼짐'}</div></div>` +
    `<button id="hold-btn" aria-pressed="${S.hold}">${S.hold ? 'HOLD 끄기' : 'HOLD 켜기'}</button>`
  $('#hold-btn').onclick = toggleHold
}

async function toggleHold() {
  const on = !D.status.hold
  if (!confirm(on ? 'HOLD 켜기 — 새 카드 게시를 모두 멈춥니다. 다음 회차부터 새 항목은 격리(Q-HOLD)로만 쌓입니다.' : 'HOLD 끄기 — 관문을 넘은 출처의 자동 게시를 다시 시작합니다.')) return
  try {
    const r = await api('/api/hold', { on })
    D.status.hold = r.hold
    const [s, a] = await Promise.all([api('/api/status'), api('/api/alerts')])
    D.status = s; D.alerts = a
    renderAll()
  } catch (e) { alert('HOLD 를 바꾸지 못했어요 — ' + e.message) }
}

// ── 지금 상태 ───────────────────────────────────────────────────────
function renderBand() {
  const S = D.status
  if (!S) { $('#band').innerHTML = failHTML(ERR.status); return }
  const head = esc(S.headline).replace(/([1-9]\d*곳 확인 필요)/, '<em>$1</em>')
  $('#band').innerHTML = `<div class="band"><div><div class="sentence">${head}</div>
      <div class="sub">${esc(S.sentence)}</div>
      <div class="sub">데이터 없음은 회색 '모름' — 정상으로 세지 않음 · 기준값(마지막 성공 48시간, 통과율 ±15%p)은 4주 회차 뒤 다시 정함 ${PROPOSAL}</div></div>
      <div>${S.hold ? pill('bad', 'HOLD — 게시 멈춤') : pill('ok', '게시 켜짐')}</div></div>
    <div class="areas">${S.areas.map((a) => `<div class="area"><b>${esc(a.name)}${pill(AREA[a.state][1], AREA[a.state][0])}</b><p>${esc(a.note)}</p></div>`).join('')}</div>`
}

function renderHealth() {
  const S = D.status, F = D.funnel
  if (!S) { $('#health').innerHTML = failHTML(ERR.status); return }
  const src = (k) => {
    const s = S.sources[k], f = F && F[k] ? F[k].total : {}, ev = (S.eval || {})[k]
    const state = !s.runs ? pill('mute', '데이터 없음') : s.ok ? pill('ok', '정상') : pill('warn', '확인 필요')
    const gate = ev && ev.passed ? `<div class="gate pass">평가 관문 통과 · 자동 게시</div>`
      : ev ? `<div class="gate shadow">평가 관문 전 · 그림자 실행 (게시 안 함) — ${esc(ev.why || '')}</div>`
      : `<div class="gate">시험 결과 없음 → 관문 전 · 새 항목은 그림자로만 쌓임</div>`
    return `<div class="card src"><h3>${swc(k)}${SRC[k]}${state}</h3>
      ${s.runs ? `<dl><dt>마지막 실행</dt><dd>${hhmm(s.last_run)}</dd><dt>마지막 성공</dt><dd>${s.last_ok ? ago(s.last_ok) : '성공 없음'}</dd>
        <dt>7일 새 항목</dt><dd>${n(f.new)}</dd><dt>7일 게시 · 격리 · 그림자</dt><dd>${n(f.published)} · ${n(f.quarantined)} · ${n(f.shadow)}</dd><dt>7일 회차</dt><dd>${n(F && F[k] ? F[k].runs : null)}</dd></dl>`
        : `<p class="hint" style="margin:10px 0 0">아직 수집 회차가 없어요. <code>python -m resume_clinic run</code> 이 돌면 마지막 실행·성공이 여기 뜹니다.</p>`}
      ${s.error ? `<div class="e">마지막 오류: ${esc(s.error)}</div>` : ''}${gate}</div>`
  }
  $('#health').innerHTML = src('youtube') + src('instagram') + evalCard()
}

function evalCard() {
  const E = D.eval
  if (!E) return `<div class="card src"><h3>오프라인 평가 관문</h3>${failHTML(ERR.eval)}</div>`
  if (!E.at) return `<div class="card src"><h3>오프라인 평가 관문${pill('mute', '데이터 없음')}</h3>
    <p class="hint" style="margin:10px 0 0">아직 시험 결과가 없어요. 정답셋(gold.json)으로 <code>python -m resume_clinic eval</code> 이 끝나면 <code>eval/latest.json</code> 이 생기고 출처별 정밀도가 여기 뜹니다. 그 전에는 어느 출처도 자동 게시하지 않습니다.</p></div>`
  const srcs = E.sources || {}
  const any = Object.values(srcs).some((s) => s.passed)
  const box = (k) => {
    const s = srcs[k]
    if (!s) return `<div><b>${SRC[k]}${pill('mute', '데이터 없음')}</b></div>`
    const m = (s.tp || 0) + (s.fp || 0)
    return `<div><b>${swc(k)}${SRC[k]}${s.passed ? pill('ok', '통과') : pill('warn', '관문 전')}</b>
      <div class="r"><span>정밀도 (기준 ≥ 0.95)</span><span>${f2(s.precision)}</span></div>
      <div class="r"><span>공개 판정</span><span>${n(s.tp)}/${n(m)}</span></div>
      ${m < 30 ? `<div class="r"><span></span><span class="hint">판단 보류 (표본 부족)</span></div>` : ''}
      <div class="r"><span>재현율</span><span>${f2(s.recall)}</span></div>
      <div class="r"><span>직군 정확도</span><span>${f2(s.group_accuracy)}</span></div>
      <div class="r"><span>광고 게시 (기준 0)</span><span>${n(s.ad_published)}</span></div>
      <div class="r"><span>정답 · 오답</span><span>${n(s.n_pos)} · ${n(s.n_neg)}</span></div>
      <div class="hint">${esc(s.why || '')}</div></div>`
  }
  return `<div class="card src"><h3>오프라인 평가 관문${any ? pill('ok', '통과한 출처 있음') : pill('warn', '통과한 출처 없음')}</h3>
    <div class="evsrc">${box('youtube')}${box('instagram')}</div>
    <div class="gate">${esc(E.model)} · 프롬프트 ${esc(E.prompt_ver)}${E.digest ? ` <code>${esc(String(E.digest).slice(0, 8))}</code>` : ''} · ${hhmm(E.at)}</div></div>`
}

function renderTiles() {
  const S = D.status, A = D.asum
  if (!S) { $('#tiles').innerHTML = ''; return }
  const T = S.totals
  const tiles = [['게시', T.published, '공개 카드', 'published'], ['격리', T.quarantined, '규칙·판정 불일치 등 — 사람 확인', 'quarantined'],
    ['제외', T.rejected, '규칙·판정에서 뺌', 'rejected'], ['그림자', T.shadow, '시험 관문 전 — 판정만', 'shadow'], ['삭제·내림', T.removed, '삭제 요청·원본 사라짐', 'removed']]
  $('#tiles').innerHTML = tiles.map((t) => `<button class="card tile" data-q="${t[3]}"><div class="k">${t[0]}</div><div class="v">${n(t[1])}</div><div class="d">${t[2]}</div></button>`).join('') +
    (A ? `<button class="card tile" data-goto="au"><div class="k">이번 주 감사</div><div class="v">${n(A.done)}<small>/${n(A.target)} 판정</small></div>
      <div class="d">${A.done < A.target ? `판단 보류 (표본 부족) · 맞음 ${n(A.correct)} · 틀림 ${n(A.wrong)}` : `정밀도 ${pct(A.precision)} · 틀림 ${n(A.wrong)}`}</div></button>`
      : `<div class="card tile">${failHTML(ERR.asum)}</div>`)
  $$('#tiles [data-q]').forEach((t) => (t.onclick = () => { IT.queue = t.dataset.q; IT.picked = null; go('it') }))
  $$('#tiles [data-goto]').forEach((t) => (t.onclick = () => go('au')))
}

function renderAlerts() {
  const A = D.alerts, el = $('#alerts')
  if (!A) { el.innerHTML = `<li>${failHTML(ERR.alerts)}</li>`; return }
  const noRuns = D.status && Object.values(D.status.sources).every((s) => !s.runs)
  const foot = `<li><span></span><div class="hint">알림 기준: 지난주에 있던 직군·주제가 이번 주 0 · 규칙 통과율 ±15%p(두 주 모두 새 항목 30건 이상일 때만) · 판정 설정 바뀜 ${PROPOSAL}</div><span></span></li>`
  if (!A.length) {
    el.innerHTML = `<li><span>${pill('mute', noRuns ? '데이터 없음' : '없음')}</span><div><div class="t">${noRuns ? '비교할 회차가 아직 없어요' : '이번 주 바뀐 것 없음'}</div>
      <div class="c">${noRuns ? '수집 회차가 2주 쌓이면 이번 주와 지난주를 비교합니다 — 그 전에는 "정상"이 아니라 "모름"입니다.' : '직군·주제·통과율·판정 설정 모두 지난주와 같은 범위'}</div></div><span></span></li>` + foot
    return
  }
  el.innerHTML = A.map((a) => `<li>${pill(a.lvl === 'warn' ? 'warn' : 'info', a.area)}<div><div class="t">${esc(a.text)}</div>
      <div class="c">${a.changed && a.changed.length ? '바뀐 것: ' + a.changed.map((c) => `<code>${esc(c)}</code>`).join(' ') : '바뀐 설정 없음 → 시장 변화 또는 수집 문제'}</div></div><span class="hint">${hhmm(a.at)}</span></li>`).join('') + foot
}

function renderFunnel() {
  const F = D.funnel, el = $('#funnel')
  if (!F) { el.innerHTML = failHTML(ERR.funnel); return }
  const codes = F.reject_codes || []
  const codesHTML = codes.length ? `<div class="codes"><span class="hint" style="align-self:center">제외 사유 (전체):</span>${codes.map((c) => `<button data-code="${esc(c.code)}" title="${esc(CODE[c.code] || '')}"><code>${esc(c.code)}</code> ${esc(CODE[c.code] || '')} ${n(c.n)}</button>`).join('')}</div>` : ''
  const Y = F.youtube.total, I = F.instagram.total
  if (!F.youtube.runs && !F.instagram.runs) {
    const seeds = (D.items || []).filter((i) => i.reason_code === 'PUB-SEED').length
    el.innerHTML = `<div class="empty"><b>아직 수집 회차가 없어요</b>최근 ${F.days}일 동안 <code>runs.jsonl</code> 에 남은 회차가 없어 흐름을 그릴 수 없어요.${seeds ? ` 지금 공개된 ${n(seeds)}편은 사람이 고른 시드(<code>PUB-SEED</code>)입니다.` : ''}</div>` + codesHTML
  } else {
    const max = Math.max(1, Y.collected, I.collected)
    const rows = [['수집', 'collected'], ['새 항목', 'new'], ['규칙 통과', 'rule_pass'], ['판정', 'judged'], ['게시', 'published'], ['격리', 'quarantined'], ['그림자', 'shadow'], ['제외', 'rejected']]
    const bar = (v, c) => `<span class="fbar" style="width:${v ? Math.max(2, (v / max) * 140) : 0}px;background:var(${c})"></span>`
    el.innerHTML = `<table class="tbl"><tr><th>단계</th><th class="n">${swc('youtube')}유튜브</th><th></th><th class="n">${swc('instagram')}인스타</th><th></th></tr>` +
      rows.map(([l, k]) => `<tr><td>${l}</td><td class="n">${n(Y[k])}</td><td>${bar(Y[k], '--yt')}</td><td class="n">${n(I[k])}</td><td>${bar(I[k], '--ig')}</td></tr>`).join('') +
      `</table><div class="hint" style="padding:8px 12px">단계마다 따로 봄, 섞은 비율 없음 · 회차 유튜브 ${n(F.youtube.runs)} · 인스타 ${n(F.instagram.runs)}${Y.new + I.new < 30 ? ' · 새 항목 30건 미만 — 통과율은 판단 보류 (표본 부족)' : ''}</div>` + codesHTML
  }
  $$('#funnel [data-code]').forEach((b) => (b.onclick = () => { IT.queue = 'rej:' + b.dataset.code; IT.picked = null; go('it') }))
}

function renderDist() {
  const Dd = D.dist, el = $('#dist')
  if (!Dd) { el.innerHTML = `<tr><td>${failHTML(ERR.dist)}</td></tr>`; return }
  const G = Object.entries(Dd.groups)
  const max = Math.max(1, ...G.map(([, v]) => Math.max(v.this_week, v.last_week)))
  const tot = Dd.total || {}
  el.innerHTML = `<tr><th>직군</th><th class="n">이번 주</th><th class="n">지난주</th><th class="n">차이</th><th>막대</th><th class="n">전체 공개</th><th>상태</th></tr>` +
    G.map(([g, v]) => { const d = v.this_week - v.last_week
      return `<tr class="${v.this_week ? '' : 'zero'}"><td>${esc(g)}</td><td class="n">${n(v.this_week)}</td><td class="n">${n(v.last_week)}</td><td class="n">${d > 0 ? '+' : ''}${d}</td>
        <td><div class="bars"><i class="b-now" style="width:${(v.this_week / max) * 100}%"></i><i class="b-prev" style="width:${(v.last_week / max) * 100}%"></i></div></td>
        <td class="n">${n(v.all)}</td><td>${!v.this_week && v.last_week ? pill('warn', '이번 주 0 — 확인') : !v.all ? pill('mute', '빈 직군 · 공통 카드만 노출') : ''}</td></tr>` }).join('') +
    `<tr><td><b>공개 카드</b></td><td class="n"><b>${n(tot.this_week)}</b></td><td class="n">${n(tot.last_week)}</td><td class="n">${tot.this_week != null ? (tot.this_week - tot.last_week > 0 ? '+' : '') + (tot.this_week - tot.last_week) : '—'}</td>
      <td colspan="3" class="hint">주제(이번 주): ${Object.entries(Dd.topics_weeks || {}).map(([t, v]) => `${TOPIC[t] || t} ${n(v.this_week)}`).join(' · ')}</td></tr>`
}

// ── 연도판 ──────────────────────────────────────────────────────────
function renderEdition() {
  const E = D.edition, head = $('#ed-head'), grid = $('#ed-grid')
  if (!E) { head.innerHTML = failHTML(ERR.edition); grid.innerHTML = ''; return }
  if (!E.exists) {
    head.innerHTML = `<div><div class="hint">연도판 · ${year}</div><h2>${year}년판이 아직 없어요</h2>
      <p class="hint" style="margin:8px 0 0;max-width:820px">연도판 "${year}년 회사가 찾은 개발자"는 수집 회차(<code>python -m resume_clinic run</code>)가 끝날 때 <code>edition.build</code> 가 만듭니다
      (손으로는 <code>python -m resume_clinic edition</code>). 직군마다 주제 문장을 고르고, 근거 세 가지 — 공개된 첨삭 카드 · 그해 공고의 자격·우대 · 취업후기(10건 이상만) — 를 따로 셉니다.
      둘 이상이 기준을 넘은 문장만 싣고, 지난해 판과 견줘 추가·유지·은퇴를 답니다. 파일 <code>editions/${year}.json</code> 이 생기면 여기에 보입니다.</p></div>
      <div class="ed-sum">${pill('mute', '데이터 없음')}</div>`
    grid.innerHTML = ''
    return
  }
  const all = Object.entries(E.groups || {}).flatMap(([g, l]) => l.map((s) => ({ ...s, g })))
  const c = (k) => all.filter((s) => edKind(s.status) === k).length
  head.innerHTML = `<div><div class="hint">연도판 · ${E.frozen ? '동결됨' + (E.frozen_at ? ' ' + hhmm(E.frozen_at) : '') : '진행 중 · 12-31 동결'} · 만든 때 ${hhmm(E.generated_at)} · 주제표 <code>${esc(E.themes_ver || '—')}</code> · ${esc(E.window_from || '')}부터</div>
      <h2>${E.year}년 회사가 찾은 개발자</h2>
      <div class="hint">근거는 출처별로 따로 — 첨삭 카드·공고·후기를 더하지 않음 · 후기 10건 미만은 '근거 부족' · 둘 이상이 기준을 넘어야 실림${E.has_previous ? '' : ` · 지난해 판이 없어 올해 문장은 모두 '추가'`}</div></div>
    <div class="ed-sum">${pill('info', '유지 ' + c('carry'))}${pill('ok', '추가 ' + c('add'))}${pill('bad', '은퇴 ' + c('retire'))}</div>`
  const title = (id) => { const it = (D.items || []).find((i) => i.id === id); return it ? ttl(it) : id }
  const RU = E.rules || {}
  const post = (ev) => ev.postings == null ? '—' : n(ev.postings) + '건' + (ev.postings_share != null ? ` (${pct(ev.postings_share)})` : '')
  const cnt = (g) => { const c = (E.counts || {})[g]; if (!c) return ''
    return `<div class="hint" style="margin-top:6px">이 직군 근거 — 공개 카드 ${n(c.cards)}편 · ${E.year} 공고 ${n(c.postings)}건${(c.posting_themes || []).length ? ` · 공고에 많이 나온 주제: ${c.posting_themes.map((t) => `${esc(t.statement)} ${pct(t.share)}`).join(' · ')}` : ''}</div>` }
  grid.innerHTML = Object.entries(E.groups || {}).map(([g, list]) => `<div class="card ed-g ${list.length ? '' : 'thin'}"><h3>${esc(g)}<span class="hint">${list.length ? list.length + '개 문장' : ''}</span></h3>` +
    (list.length ? list.map((s) => { const k = edKind(s.status), ev = s.evidence || {}
      return `<div class="stmt" data-g="${esc(g)}" data-k="${esc(s.key)}"><div class="head" tabindex="0" role="button" aria-expanded="false">${pill(ED[s.status] ? ED[s.status][1] : 'mute', ED[s.status] ? ED[s.status][0] : s.status)} <span class="s ${k === 'retire' ? 'ret' : ''}">${esc(s.statement)}</span>
        <div class="evl">첨삭 카드 ${n(ev.cards)}편 · 후기 ${ev.stories == null ? '근거 부족' : n(ev.stories) + '건'} · 공고 ${post(ev)}</div></div>
        <div class="why"><div class="evc"><div><b>${n(ev.cards)}</b><span>첨삭 카드 (기준 ${n(RU.min_cards ?? 2)}편)</span></div><div class="${ev.stories == null ? 'thin' : ''}"><b>${ev.stories == null ? '근거 부족' : n(ev.stories)}</b><span>취업후기 (${n(RU.k_stories ?? 10)}건 이상만)</span></div><div class="${ev.postings == null ? 'thin' : ''}"><b>${ev.postings_share != null ? pct(ev.postings_share) : ev.postings == null ? '—' : n(ev.postings)}</b><span>공고 자격·우대${ev.postings != null ? ` ${n(ev.postings)}/${n(ev.postings_total)}건` : ''}${RU.min_share != null ? ` (기준 ${pct(RU.min_share)})` : ''}</span></div></div>
          <div class="hint" style="margin-bottom:6px">세 근거는 더하지 않음 · 기준값 ${PROPOSAL}</div>
          <div><b>사유</b> ${esc(s.reason)} · <code>${esc(s.key)}</code></div>
          <div class="sub-h" style="margin-top:10px"><span>근거 카드 ${n((s.card_ids || []).length)} — 누르면 그 카드의 결정 기록</span></div>
          ${(s.card_ids || []).length ? s.card_ids.map((id) => `<div class="cardlink" data-id="${esc(id)}" tabindex="0">${swc(id.startsWith('yt:') ? 'youtube' : 'instagram')}<span class="tt">${esc(title(id))}</span></div>`).join('') : '<p class="hint">연결된 카드 없음</p>'}
          <button data-edtrace="edition:${E.year}:${esc(g)}:${esc(s.key)}" style="margin-top:8px">이 문장의 결정 기록</button></div></div>` }).join('')
      : `<p class="hint">${E.year} 근거 부족 — 둘 이상의 근거가 기준을 넘은 문장이 없어요. 공개 화면엔 '공통' 카드가 보입니다.</p>`) + cnt(g) + `</div>`).join('')
  $$('#ed-grid .stmt > .head').forEach((h) => { const t = () => { const o = h.parentElement.classList.toggle('open'); h.setAttribute('aria-expanded', o) }
    h.onclick = t; h.onkeydown = (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); t() } } })
  $$('#ed-grid .cardlink').forEach((a) => { a.onclick = () => openTrace(a.dataset.id); a.onkeydown = (e) => { if (e.key === 'Enter') openTrace(a.dataset.id) } })
  $$('#ed-grid [data-edtrace]').forEach((b) => (b.onclick = () => openTrace(b.dataset.edtrace)))
}

// ── 주간 감사 ───────────────────────────────────────────────────────
const auList = () => [...(D.sample || []), ...AU.extra.filter((x) => !(D.sample || []).some((s) => s.id === x.id))]
const auLabel = (id) => AU.local[id] || (D.asum && D.asum.labels ? D.asum.labels[id] : null)

function renderAudit() {
  const A = D.asum
  if (!A || !D.sample) {
    $('#au-cnt').textContent = '—'
    $('#au-head').innerHTML = failHTML(ERR.asum || ERR.sample); $('#au-list').innerHTML = ''; return
  }
  $('#au-cnt').textContent = `${A.done}/${A.target}`
  $('#au-head').innerHTML = `<div><b>${esc(A.week)} 표본</b><div class="hint">시드 ${esc(A.seed)} · 이번 주 고정 · 목표 ${n(A.target)}</div></div>
    <div class="prog" role="progressbar" aria-valuemin="0" aria-valuemax="${A.target}" aria-valuenow="${A.done}"><i style="width:${Math.min(100, (A.done / A.target) * 100)}%"></i></div>
    <div class="num"><b>${n(A.done)} / ${n(A.target)}</b><div class="hint">${A.done < A.target ? `맞음 ${n(A.correct)} · 틀림 ${n(A.wrong)} — 판단 보류 (표본 부족)` : `정밀도 ${pct(A.precision)} (맞음 ${n(A.correct)} · 틀림 ${n(A.wrong)})`}</div></div>`
  const L = auList()
  if (!L.length) { $('#au-list').innerHTML = `<div class="card empty" style="margin-top:12px"><b>이번 주 표본으로 볼 항목이 없어요</b>항목이 아직 없거나, 남은 항목을 지난 주들에 모두 판정했어요.</div>`; return }
  AU.cur = Math.min(AU.cur, L.length - 1)
  $('#au-list').innerHTML = L.map((it, k) => { const lb = auLabel(it.id), rv = lb && itemCache.get(it.id)
    return `<div class="card acard ${k === AU.cur ? 'cur' : ''}" data-k="${k}" data-id="${esc(it.id)}"><div><div class="t">${k + 1}. ${esc(ttl(it))}</div>
      <div class="m">${swc(it.source)}${SRC[it.source] || ''} · ${esc(chan(it))} · ${esc(it.published_on || '날짜 모름')} · 직군 ${esc((it.groups || []).join(', ') || '없음')} · ${esc(TOPIC[it.topic] || it.topic || '주제 없음')}${it.url ? ` · <a href="${esc(it.url)}" target="_blank" rel="noopener">원본 ↗</a>` : ''}</div>
      ${it.takeaway ? `<div class="tk">한 줄: ${esc(it.takeaway)}</div>` : ''}</div>
      <div class="q"><button data-l="correct" class="${lb && lb.label === 'correct' ? 'sel-ok' : ''}" aria-pressed="${!!(lb && lb.label === 'correct')}">맞음 (1)</button>
        <button data-l="wrong" class="${lb && lb.label === 'wrong' ? 'sel-bad' : ''}" aria-pressed="${!!(lb && lb.label === 'wrong')}">틀림 (2)</button>
        <input placeholder="이유 (틀림이면 필수)" maxlength="120" data-r value="${esc(lb ? lb.reason : '')}"><div class="msg" data-msg></div></div>
      ${lb ? `<div class="reveal">저장됨 (${lb.label === 'correct' ? '맞음' : '틀림'}) → 시스템 결정: ${rv ? `${stPill(rv.item.status)} <code>${esc(rv.item.reason_code || '-')}</code> ${esc(rv.item.reason || '')}` : '불러오는 중…'} · <a href="#" data-tr>결정 기록 보기</a></div>` : ''}</div>` }).join('')
  $$('#au-list .acard').forEach((c) => {
    const id = c.dataset.id, k = Number(c.dataset.k)
    c.onclick = (e) => { if (AU.cur !== k && !e.target.closest('button,input,a')) { AU.cur = k; $$('#au-list .acard').forEach((x) => x.classList.toggle('cur', x === c)) } }
    $$('button[data-l]', c).forEach((b) => (b.onclick = () => { AU.cur = k; saveLabel(id, b.dataset.l) }))
    const inp = $('input[data-r]', c)
    inp.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); saveLabel(id, 'wrong') } }
    const tr = $('[data-tr]', c); if (tr) tr.onclick = (e) => { e.preventDefault(); openTrace(id) }
    if (auLabel(id) && !itemCache.get(id)) fetchItem(id).then(() => { if (tab === 'au') renderAudit() }).catch(() => {})
  })
}

async function saveLabel(id, label) {
  const card = $(`#au-list .acard[data-id="${CSS.escape(id)}"]`)
  const reason = card ? $('input[data-r]', card).value.trim() : ''
  if (label === 'wrong' && !reason) {
    if (card) { $('[data-msg]', card).textContent = '틀림은 이유가 필요해요 — 적고 Enter'; $('input[data-r]', card).focus() }
    return
  }
  try {
    await api('/api/audit', { id, label, reason })
    AU.local[id] = { label, reason }
    itemCache.delete(id)
    D.asum = await api('/api/audit/summary')
    await fetchItem(id)
    const L = auList()
    if (AU.cur < L.length - 1 && L[AU.cur] && L[AU.cur].id === id) AU.cur++
    renderAudit(); renderTiles()
    const next = $('#au-list .acard.cur'); if (next) next.scrollIntoView({ block: 'nearest' })
  } catch (e) { if (card) $('[data-msg]', card).textContent = '저장 못 함 — ' + e.message }
}

// ── 항목 찾기 (시안 C) ───────────────────────────────────────────────
function queues() {
  const it = D.items || []
  const q = [
    ['quarantined', '격리 — 판정 대기', (i) => i.status === 'quarantined', 'warn'],
    ['disagree', '규칙·판정 불일치', (i) => i.reason_code === 'Q-DISAGREE', 'warn'],
    ['shadow', '그림자 (관문 전)', (i) => i.status === 'shadow', ''],
    ['llm-reject', '판정 모델이 뺀 것', (i) => i.llm && i.llm.verdict === 'reject', ''],
    ['published', '게시됨', (i) => i.status === 'published', ''],
    ['rejected', '제외됨 — 전체', (i) => i.status === 'rejected', ''],
  ]
  const codes = {}
  it.filter((i) => i.status === 'rejected').forEach((i) => { const c = i.reason_code || '-'; codes[c] = (codes[c] || 0) + 1 })
  Object.entries(codes).sort((a, b) => b[1] - a[1]).forEach(([c]) => q.push(['rej:' + c, c + (CODE[c] ? ' ' + CODE[c] : ''), (i) => i.status === 'rejected' && (i.reason_code || '-') === c, '', true]))
  q.push(['removed', '삭제·내림', (i) => i.status === 'removed', 'bad'])
  q.push(['all', '전체', () => true, ''])
  return q
}

function currentRows() {
  const Q = queues(), qq = Q.find((x) => x[0] === IT.queue) || Q[Q.length - 1]
  const t = IT.q.trim().toLowerCase()
  const rows = (D.items || []).filter(qq[2]).filter((i) => !IT.src || i.source === IT.src)
    .filter((i) => !t || `${i.title || ''} ${i.channel || ''} ${i.id} ${i.url || ''} ${i.reason_code || ''}`.toLowerCase().includes(t))
  return [qq, rows]
}

function renderRail() {
  const el = $('#rail'), S = D.status
  if (!D.items) { el.innerHTML = failHTML(ERR.items); return }
  const Q = queues()
  if (!IT.queue || !Q.some((x) => x[0] === IT.queue)) {
    const first = ['quarantined', 'shadow', 'published'].find((k) => (D.items || []).some(Q.find((x) => x[0] === k)[2]))
    IT.queue = first || 'all'
  }
  let h = S ? `<div class="rstat"><b>${esc(S.hold ? 'HOLD — 게시 멈춤' : S.headline)}</b>${S.areas.map((a) => `<div class="ar"><span>${esc(a.name)}</span>${pill(AREA[a.state][1], AREA[a.state][0])}</div>`).join('')}</div>` : failHTML(ERR.status)
  h += `<h2>조사할 줄</h2>` + Q.map(([k, l, f, cls, sub]) => { const c = D.items.filter(f).length
    return `<button class="qb ${sub ? 'sub' : ''} ${IT.queue === k ? 'on' : ''}" data-q="${esc(k)}"><span>${esc(l)}</span><span class="c ${c ? cls : ''}">${n(c)}</span></button>` }).join('')
  h += `<h2>바뀐 것 (드리프트)</h2>` + (D.alerts ? (D.alerts.length ? D.alerts.map((a) => `<div class="drift">${pill(a.lvl === 'warn' ? 'warn' : 'info', a.area)} ${esc(a.text)}</div>`).join('') : `<div class="drift hint">이번 주 vs 지난주 바뀐 것 없음${S && Object.values(S.sources).every((s) => !s.runs) ? ' — 회차가 없어 비교 못 함' : ''}</div>`) : failHTML(ERR.alerts))
  const F = D.funnel
  if (F) {
    h += `<h2>7일 흐름</h2><div class="mini">${!F.youtube.runs && !F.instagram.runs ? '<span class="hint">아직 수집 회차가 없어요</span>' : `<table><tr><th></th><th>${swc('youtube')}유튜브</th><th>${swc('instagram')}인스타</th></tr>${[['수집', 'collected'], ['새 항목', 'new'], ['규칙 통과', 'rule_pass'], ['게시', 'published'], ['격리', 'quarantined'], ['그림자', 'shadow'], ['제외', 'rejected']].map(([l, k]) => `<tr><td>${l}</td><td class="num">${n(F.youtube.total[k])}</td><td class="num">${n(F.instagram.total[k])}</td></tr>`).join('')}</table>`}</div>`
  }
  if (D.dist) {
    const empty = Object.entries(D.dist.groups).filter(([, v]) => !v.this_week)
    h += `<h2>빈 직군 (이번 주 공개 0)</h2><div class="mini">${empty.length ? empty.map(([g, v]) => `<div class="ar"><span>${esc(g)}</span>${v.last_week ? pill('warn', '지난주 ' + v.last_week) : `<span class="hint">${v.all ? '전체 ' + v.all : '계속 0'}</span>`}</div>`).join('') : '<span class="hint">없음</span>'}</div>`
  }
  el.innerHTML = h
  $$('#rail [data-q]').forEach((b) => (b.onclick = () => { IT.queue = b.dataset.q; IT.picked = null; renderRail(); renderList(); renderWhy() }))
}

function renderList() {
  const el = $('#list')
  if (!D.items) { el.innerHTML = failHTML(ERR.items); return }
  const [qq, rows] = currentRows()
  if (!IT.picked && rows.length) IT.picked = rows[0].id
  const focused = document.activeElement && document.activeElement.id
  el.innerHTML = `<div class="lhead"><h2>${esc(qq[1])}<small>${n(rows.length)}건 · GET /api/items</small></h2><p>항목을 고르면 오른쪽에 항목 필드와 결정 기록이 단계별로 나옵니다.</p>
    <div class="f"><input id="search" placeholder="제목 · 채널 · id(yt:… / ig:…) · URL · 사유 코드" value="${esc(IT.q)}" aria-label="찾기">
    <select id="f-src" aria-label="출처"><option value="">모든 출처</option><option value="youtube" ${IT.src === 'youtube' ? 'selected' : ''}>유튜브</option><option value="instagram" ${IT.src === 'instagram' ? 'selected' : ''}>인스타그램</option></select></div></div>` +
    (rows.length ? rows.map((i) => `<div class="row ${IT.picked === i.id ? 'on' : ''}" data-id="${esc(i.id)}" tabindex="0"><div class="t">${esc(ttl(i))}</div><div class="r">${stPill(i.status)}</div>
      <div class="m">${swc(i.source)}${SRC[i.source] || ''} · ${esc(chan(i))} · ${esc(i.published_on || '날짜 모름')} · ${esc((i.groups || []).join(', ') || '직군 없음')} · <code>${esc(i.reason_code || '-')}</code></div></div>`).join('')
      : `<div class="empty"><b>${(D.items || []).length ? '이 줄에 항목이 없어요' : '아직 항목이 없어요'}</b>${(D.items || []).length ? '다른 줄을 고르거나 찾기 조건을 바꿔 보세요.' : '수집 회차나 시드가 들어오면 items.json 에서 읽습니다.'}</div>`)
  const se = $('#search')
  se.oninput = () => { IT.q = se.value; IT.picked = null; renderList(); renderWhy(); const s = $('#search'); s.focus(); s.setSelectionRange(IT.q.length, IT.q.length) }
  $('#f-src').onchange = (e) => { IT.src = e.target.value; IT.picked = null; renderList(); renderWhy() }
  if (focused === 'search') { se.focus(); se.setSelectionRange(IT.q.length, IT.q.length) }
  $$('#list .row').forEach((r) => { const pick = () => { IT.picked = r.dataset.id; $$('#list .row').forEach((x) => x.classList.toggle('on', x === r)); renderWhy() }
    r.onclick = pick; r.onkeydown = (e) => { if (e.key === 'Enter') pick() } })
}

async function fetchItem(id) {
  if (itemCache.has(id)) return itemCache.get(id)
  const r = await api('/api/item?id=' + encodeURIComponent(id))
  itemCache.set(id, r)
  return r
}

async function renderWhy() {
  const el = $('#why')
  const id = IT.picked
  if (!id) { el.innerHTML = `<div class="lab"><span>왜 이렇게 했지 — 결정 기록</span></div><p class="hint">가운데 목록에서 항목을 고르세요.</p>`; return }
  if (!itemCache.has(id)) el.innerHTML = `<div class="lab"><span>왜 이렇게 했지 — 결정 기록</span><span>GET /api/item?id=</span></div><p class="hint">불러오는 중…</p>`
  try {
    const r = await fetchItem(id)
    if (IT.picked !== id) return
    const inSample = auList().some((x) => x.id === id)
    el.innerHTML = `<div class="lab"><span>왜 이렇게 했지 — 결정 기록</span><span>GET /api/item?id=</span></div>${traceHTML(r, id)}` +
      (r.item ? `<div style="display:flex;gap:8px;margin-top:16px"><button id="goaudit">${inSample ? '감사 표본에서 보기' : '이 항목 감사하기'}</button>${r.item.channel ? `<button id="samech">같은 채널 결정 보기</button>` : ''}</div>` : '')
    const ga = $('#goaudit')
    if (ga) ga.onclick = () => {
      const it = r.item
      if (!inSample) AU.extra.push({ id: it.id, source: it.source, url: it.url, title: it.title, channel: it.channel_kind === 'individual' ? null : it.channel,
        published_on: it.published_on, groups: it.groups, topic: it.topic, takeaway: it.takeaway })
      AU.cur = auList().findIndex((x) => x.id === it.id); go('au')
    }
    const sc = $('#samech')
    if (sc) sc.onclick = () => { IT.queue = 'all'; IT.q = r.item.channel; renderRail(); renderList() }
  } catch (e) { if (IT.picked === id) el.innerHTML = failHTML(e) }
}

// ── 결정 기록(항목 찾기 오른쪽 · 다른 탭의 서랍이 같이 쓴다) ──────────
function traceHTML(r, id) {
  const it = r.item, tr = r.trace || []
  let h = ''
  if (it) {
    const llm = it.llm
    const f = [
      ['직군', (it.groups || []).map((g) => esc(g)).join(', ') || '없음'],
      ['주제', esc(TOPIC[it.topic] || it.topic || '—')],
      ['사유', `<code>${esc(it.reason_code || '-')}</code> ${esc(CODE[it.reason_code] || '')} — ${esc(it.reason || '')}`],
      ['규칙 걸림', (it.rule_hits || []).length ? it.rule_hits.map((c) => `<code>${esc(c)}</code>`).join(' ') : '없음'],
      ['판정 모델', llm ? `${esc(llm.model)} · 프롬프트 ${esc(llm.prompt_ver)}${llm.digest ? ` <code>${esc(String(llm.digest).slice(0, 8))}</code>` : ''} · ${llm.verdict === 'publish' ? '공개' : '제외'} · 확신 ${f2(llm.confidence)}<br><span class="t-model">모델이 적은 이유 — 검증 안 됨</span> ${esc(llm.reason || '')}` : '부르지 않음'],
      ['한 줄', it.takeaway ? `${esc(it.takeaway)} <span class="hint">(근거: ${esc(it.takeaway_basis || '—')})</span>` : '없음'],
      ['광고', it.ad ? pill('bad', '광고·협찬') : it.ad === false ? '아님' : '—'],
      ['게시일', `${esc(it.published_on || '모름')} <span class="hint">(${esc(it.date_source || '출처 모름')})</span>`],
      ['길이 · 조회', `${dur(it.duration_s)} · ${n(it.views)}`],
      ['처음 본 때', hhmm(it.first_seen)], ['결정', `${hhmm(it.decided_at)}${it.decided_by ? ' · ' + esc(it.decided_by === 'human' ? '사람' : it.decided_by) : ''}`],
      ['연도판', esc(it.edition_year || '—')],
    ]
    h += `<div class="trace-head"><div class="trace-meta">${stPill(it.status)} <code>${esc(it.id)}</code> · ${swc(it.source)}${SRC[it.source] || ''} · ${esc(chan(it))}</div>
      <h3>${esc(ttl(it))}</h3></div><dl class="fields">${f.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join('')}</dl>`
  } else {
    h += `<div class="trace-head"><div class="trace-meta">${pill('info', '연도판 문장')} <code>${esc(id)}</code></div><h3>${esc(String(id).split(':').slice(2).join(' · '))}</h3></div>`
  }
  h += `<div class="sub-h"><span>단계별 결정 기록 ${n(tr.length)}건</span><span>decisions/&lt;연도&gt;.jsonl</span></div>`
  h += tr.length ? `<ol class="trace">${tr.map((e, i) => { const R = RES[e.result] || [e.result || '—', 'mute']
    return `<li class="t-${R[1]}"><div class="t-step"><span class="t-n">${i + 1}</span>${esc(STEP[e.step] || e.step)} <code>${esc(e.step)}</code>${pill(R[1], R[0])}<span class="t-ts">${hhmm(e.ts)}</span></div>
      <div class="t-codes">${(e.codes || []).map((c) => `<code>${esc(c)}</code>`).join(' ')}</div>
      <div class="t-detail">${e.step === 'judge' && e.detail ? '<span class="t-model">모델이 적은 이유 — 검증 안 됨</span> ' : ''}${esc(e.detail || '')}</div></li>` }).join('')}</ol>`
    : `<p class="hint">결정 기록이 없어요 — 이 항목은 기록이 남기 전에 들어왔거나 아직 판정되지 않았어요.</p>`
  h += `<div class="trace-foot">${it && it.url ? `<a href="${esc(it.url)}" target="_blank" rel="noopener">원본 열기 ↗</a> · ` : ''}사실만 적음 · 캡션 원문은 보여주지 않음</div>`
  return h
}

async function openTrace(id) {
  if (tab === 'it') { IT.picked = id; if (!currentRows()[1].some((i) => i.id === id)) { IT.queue = 'all'; IT.q = '' } renderRail(); renderList(); renderWhy(); return }
  $('#trace').innerHTML = '<p class="hint">불러오는 중…</p>'
  document.body.classList.add('drawer-on'); $('#close').focus()
  try { $('#trace').innerHTML = traceHTML(await fetchItem(id), id) } catch (e) { $('#trace').innerHTML = failHTML(e) }
}
function closeTrace() { document.body.classList.remove('drawer-on') }

// ── 탭 · 키보드 ─────────────────────────────────────────────────────
function go(t) {
  tab = t
  $$('#tabs button.t').forEach((b) => b.classList.toggle('on', b.dataset.tab === t))
  $$('.tab').forEach((s) => s.classList.toggle('on', s.id === 'tab-' + t))
  document.body.classList.toggle('it-mode', t === 'it')
  try { history.replaceState(null, '', '#' + t) } catch {}
  if (t === 'it') { renderRail(); renderList(); renderWhy() }
  if (t === 'au') renderAudit()
}
$$('#tabs button.t').forEach((b) => (b.onclick = () => go(b.dataset.tab)))
$('#refresh').onclick = loadAll
$('#scrim').onclick = closeTrace
$('#close').onclick = closeTrace
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') { closeTrace(); return }
  if (tab !== 'au' || document.body.classList.contains('drawer-on')) return
  if (e.target.closest && e.target.closest('input,textarea,select')) return
  const L = auList()
  if (!L.length || e.ctrlKey || e.metaKey || e.altKey) return
  const cur = L[AU.cur]
  if (e.key === '1') { e.preventDefault(); saveLabel(cur.id, 'correct') }
  else if (e.key === '2') { e.preventDefault(); saveLabel(cur.id, 'wrong') }
  else if (e.key === 'ArrowDown' || e.key === 'j') { e.preventDefault(); AU.cur = Math.min(L.length - 1, AU.cur + 1); renderAudit(); $('#au-list .acard.cur').scrollIntoView({ block: 'nearest' }) }
  else if (e.key === 'ArrowUp' || e.key === 'k') { e.preventDefault(); AU.cur = Math.max(0, AU.cur - 1); renderAudit(); $('#au-list .acard.cur').scrollIntoView({ block: 'nearest' }) }
})

const start = (location.hash || '').slice(1)
if (['ov', 'ed', 'au', 'it'].includes(start)) go(start)
loadAll()
