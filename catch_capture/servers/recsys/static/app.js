"use strict";
/* 추천 품질 콘솔(8773) — 해시 주소가 페이지다: #/overview · #/why/<A>[/<B>] · #/rules · #/concentration ·
 * #/accuracy · #/rating · #/cycles · #/settings. 일을 하는 버튼은 서버 작업이 되고(GET /api/jobs/<id>),
 * 단계 목록이 채워지는 것을 화면이 폴링해 그린다. 색은 문제에만, 정상은 회색 ✓ 글자. */

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (n) => (n == null ? "" : Number(n).toLocaleString("ko-KR"));
const pct = (x, d = 1) => (x * 100).toFixed(d);
const hm = (iso) => (iso ? String(iso).slice(11, 16) : "");
const mdhm = (iso) => (iso ? `${String(iso).slice(5, 7)}-${String(iso).slice(8, 10)} ${String(iso).slice(11, 16)}` : "");
const sgn = (d) => (d < 0 ? "−" : "+") + Math.abs(d).toFixed(3);
const MOBILE = () => window.matchMedia("(max-width: 900px)").matches;

async function api(path, opt) {
  const r = await fetch(path, opt);
  const j = await r.json().catch(() => ({ error: `HTTP ${r.status}` }));
  if (!r.ok) { const e = new Error(j.error || `HTTP ${r.status}`); e.data = j; e.status = r.status; throw e; }
  return j;
}
const post = (p, body) => api(p, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
const store = {
  get(k) { try { return localStorage.getItem(k); } catch (_) { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch (_) {} },
};

const S = {
  sum: null, offline: false, lastOk: 0, route: { page: "overview", args: [] },
  jobs: [], panelOpen: false, why: null, ablJob: null, oll: null,
  judge: store.get("recsys-judge") || "", rate: null, skip: [],
};

// ── 작은 부품 ───────────────────────────────────────────────────────
const LV = { ok: "정상", bad: "확인 필요", warn: "확인 필요", unknown: "모름" };
function cst(level, text) {
  const cls = level === "unknown" ? "unknown" : level;
  return `<span class="cst ${cls}">${esc(text ?? LV[level] ?? "")}</span>`;
}
function kpi(o) {
  const tag = o.href ? "a" : "div";
  const sub = MOBILE() && o.subm ? o.subm : o.sub;
  return `<${tag} class="kpi"${o.href ? ` href="${o.href}"` : ""}>
    <div class="k-lab">${esc(o.lab)}</div>
    <div class="k-val ${o.valCls || ""}">${esc(o.val)}${o.unit ? `<span class="u">${esc(o.unit)}</span>` : ""}</div>
    <div class="k-chip">${o.chip || ""}</div>
    <div class="k-sub" title="${esc(sub)}">${esc(sub)}</div></${tag}>`;
}
const mhead = (t, hint, right = "") =>
  `<div class="mhead"><h3>${esc(t)}</h3>${hint ? `<span class="hint">${hint}</span>` : ""}${right ? `<span style="margin-left:auto">${right}</span>` : ""}</div>`;
const phead = (title, desc, right = "") =>
  `<div class="phead"><div><h2 class="ptitle">${esc(title)}</h2>${desc ? `<p class="pdesc">${desc}</p>` : ""}</div>${right}</div>`;
const fold = (title, hint, body, open = false, id = "") =>
  `<details class="panel mfold"${open ? " open" : ""}${id ? ` id="${id}"` : ""}><summary>${esc(title)}<span class="hint">${hint || ""}</span></summary><div class="fbody">${body}</div></details>`;

// ── 요약(60초 캐시) · 연결 ──────────────────────────────────────────
async function loadSummary() {
  try {
    const s = await api("/api/summary");
    S.sum = s; S.offline = false; S.lastOk = Date.now();
    store.set("recsys-last", JSON.stringify({ at: Date.now(), s }));
  } catch (e) {
    S.offline = true;
    if (!S.sum) {
      try { const c = JSON.parse(store.get("recsys-last") || "null"); if (c) { S.sum = c.s; S.lastOk = c.at; } } catch (_) {}
    }
  }
  paintShell();
  return S.sum;
}

function paintShell() {
  const s = S.sum;
  document.body.classList.toggle("offline", S.offline);
  const conn = $("connState");
  conn.textContent = S.offline ? "연결 끊김" : "연결됨";
  conn.classList.toggle("off", S.offline);
  if (s) {
    $("updated").textContent = S.offline ? `마지막 값 ${hm(s.at)}` : `요약 ${hm(s.at)} 기준`;
    const ar = s.status.areas;
    const nr = $("navRules");
    const det = s.rules.detectors, inv = Object.values(s.rules.invariants).reduce((a, b) => a + b, 0);
    nr.className = "navbadge" + (ar.rules.level === "bad" ? " bad" : ar.rules.level === "warn" ? " warn" : "");
    nr.textContent = ar.rules.level === "ok" ? "" : fmt(inv || det.same_name_pairs || det.job_dup_pairs);
    const nc = $("navConc");
    nc.className = "navbadge" + (ar.concentration.level === "warn" ? " warn" : "");
    nc.textContent = ar.concentration.level === "warn" ? "1" : "";
    paintCycleSel();
  }
}

async function paintCycleSel() {
  const sel = $("cycleSel");
  if (!S.sum) return;
  const cur = S.sum.cycle_id;
  if (sel.dataset.cur === cur && sel.options.length) return;
  sel.dataset.cur = cur;
  let items = [];
  try { items = (await api("/api/history")).items; } catch (_) {}
  const ids = [...new Set(items.map((r) => r.cycle_id).filter((x) => x && x !== cur))].reverse();
  sel.innerHTML = `<option value="">회차 ${esc(mdhm(cur))}</option>` +
    ids.map((c) => `<option value="${esc(c)}">지난 회차 ${esc(mdhm(c))}</option>`).join("");
}

// ── 라우터 ─────────────────────────────────────────────────────────
function parseHash() {
  const h = location.hash.replace(/^#\/?/, "");
  const [page, ...rest] = h.split("/");
  return { page: page || "overview", args: rest.filter(Boolean).map(decodeURIComponent) };
}
function setActive(page) {
  const tab = page === "rating" ? "accuracy" : page;
  document.querySelectorAll("#tabs a").forEach((a) => {
    const on = a.dataset.tab === tab;
    a.classList.toggle("active", on);
    if (on && MOBILE()) { const t = $("tabs"); t.scrollLeft = Math.max(0, a.offsetLeft - (t.clientWidth - a.offsetWidth) / 2); }
  });
  setTimeout(updateArrows, 50);
}
let renderSeq = 0;
async function render() {
  const r = parseHash();
  S.route = r;
  setActive(r.page);
  const seq = ++renderSeq;
  const fn = PAGES[r.page] || PAGES.overview;
  try {
    await fn(r.args, seq);
  } catch (e) {
    if (seq !== renderSeq) return;
    $("main").innerHTML = phead("불러오지 못했습니다", esc(e.message)) +
      `<div class="panel empty">${cst("unknown", "서버 응답 없음")}<p>python -m servers.recsys.server 가 떠 있는지, DB(5433)가 살아 있는지 확인하세요.</p></div>`;
  }
}
const main = (html, seq) => { if (seq === undefined || seq === renderSeq) $("main").innerHTML = html; return seq === undefined || seq === renderSeq; };

// ── ① 개요 ──────────────────────────────────────────────────────────
function areaChip(a, okText = "정상") {
  if (a.level === "ok") return cst("ok", okText);
  if (a.level === "unknown") return cst("unknown", a.reason.startsWith("판정") ? "데이터 없음" : a.reason);
  return cst(a.level, a.reason);
}
function kpiBand(s) {
  const ar = s.status.areas, cov = s.coverage, ru = s.rules, con = s.concentration, lab = s.labels;
  const inv = Object.values(ru.invariants).reduce((a, b) => a + b, 0);
  const det = ru.detectors;
  const rulesVal = inv || det.same_name_pairs;
  return `<div class="panel kpis">` +
    kpi({ lab: "파이프라인·신선도", val: cov.shown_fill != null ? pct(cov.shown_fill) : "계산 전", unit: cov.shown_fill != null ? " %" : "",
      valCls: ar.pipeline.level === "bad" ? "bad" : "", chip: areaChip(ar.pipeline), href: "#/settings",
      sub: `5개 채운 출발 공고 · 저장 기준 ${pct(cov.stored_fill)}%`, subm: "화면 기준 5개 채움" }) +
    kpi({ lab: "규칙·결함", val: fmt(rulesVal), unit: " 쌍", valCls: ar.rules.level === "bad" ? "bad" : "", href: "#/rules",
      chip: ar.rules.level === "ok" ? cst("ok", "정상") : cst(ar.rules.level, inv ? "불변 규칙 위반" : "감지기 걸림"),
      sub: `불변 규칙 위반 ${inv} · 회사 ${fmt(det.same_name_companies)}쌍`, subm: `불변 규칙 위반 ${inv}` }) +
    kpi({ lab: "쏠림", val: fmt(con.max_hits), unit: " 회", chip: areaChip(ar.concentration), href: "#/concentration",
      sub: `한 공고 최대 횟수 · 지니 ${con.gini?.toFixed(2)}`, subm: "한 공고 최대 횟수" }) +
    kpi({ lab: "정답도", val: lab.headline != null ? pct(lab.headline) : String(lab.main_full), unit: lab.headline != null ? " %" : ` / ${lab.main_sources || 30}`,
      chip: areaChip(ar.accuracy), href: "#/accuracy",
      sub: lab.headline != null ? "상위 5개 중 판정 2 이상 · 구간 가중" : `판정을 마친 출발 공고 · 세트 ${lab.main_sources || 30}개`, subm: "판정한 출발 공고" }) +
    `</div>`;
}
function stageRows(s) {
  const p = s.pipeline.job, cov = s.coverage, ru = s.rules, on = s.online, lab = s.labels;
  const inv = Object.values(ru.invariants).reduce((a, b) => a + b, 0);
  const kinds = (ru.detectors.same_name_pairs ? 1 : 0) + (ru.detectors.job_dup_pairs ? 1 : 0);
  const pend = p.embed_pending / Math.max(cov.active, 1);
  const rows = [
    { lv: pend > 0.05 ? "bad" : "ok", name: "임베딩", sub: `모집중 ${fmt(cov.active)}건 · 대기 ${fmt(p.embed_pending)}`, r: hm(p.embedded_at), href: "#/settings" },
    { lv: s.status.areas.pipeline.reason.startsWith("유사도") ? "bad" : "ok", name: "유사도 계산", sub: `출발 ${fmt(p.sources)} × 상위 ${s.config.top_k} = ${fmt(p.pairs)}쌍`, r: hm(p.computed_at), href: "#/concentration" },
    { lv: s.status.areas.rules.level, name: "규칙", sub: `불변 규칙 위반 ${inv} · 감지기 ${kinds}종 걸림`, r: hm(p.computed_at), href: "#/rules" },
    { lv: "unknown", name: "화면 노출", sub: "노출 기록이 없어 저장 목록만 셈", r: "기록 없음", href: "#/accuracy" },
    { lv: "unknown", name: "클릭", sub: "노출 이벤트가 없어 클릭률 계산 불가", r: `최근 ${on.days}일 ${fmt(on.clicks)}건`, href: "#/accuracy" },
    { lv: lab.first_pass ? (lab.headline != null ? "ok" : "unknown") : "unknown", name: "사람 판정", sub: `판정 ${fmt(lab.first_pass)}건`, r: lab.first_pass ? `출발 ${lab.main_full}/${lab.main_sources}` : "기록 없음", href: "#/accuracy" },
  ];
  return `<div class="stg head"><span>상태</span><span>단계</span><span class="r">마지막</span><span></span></div>` +
    rows.map((x) => `<a class="stg" href="${x.href}"><span class="st-col">${cst(x.lv === "warn" ? "warn" : x.lv)}</span>
      <span class="stg-n"><b>${esc(x.name)}</b><small>${esc(x.sub)}${MOBILE() ? ` · ${esc(x.r)}` : ""}</small></span>
      <span class="r">${esc(x.r)}</span><span class="stg-arr">›</span></a>`).join("");
}
function fixItems(s) {
  const ru = s.rules, det = ru.detectors, lab = s.labels;
  const inv = Object.values(ru.invariants).reduce((a, b) => a + b, 0);
  const out = [];
  if (inv) out.push({ t: "추천기 규칙이 새고 있음", chip: cst("bad", "규칙"), d: `같은 계열 ${ru.invariants.same_group} · 회사 상한 넘음 ${ru.invariants.over_company_cap} · 점수 띠 밖 ${ru.invariants.out_of_band} — 0 이어야 합니다.`, a: ["규칙·결함 보기 ›", "#/rules"] });
  if (det.same_name_companies) out.push({ t: "회사 레코드가 갈라져 같은 회사끼리 추천", chip: cst("bad", "감지기"),
    d: `<span id="fixEx">데이블(Dable) ↔ (주)데이블</span>처럼 표기만 다른 회사가 따로 저장됨(회사 ${fmt(det.same_name_companies)}쌍 · 추천 ${fmt(det.same_name_pairs)}쌍). 사람이 같은 회사라고 확인한 쌍만 합칩니다.`,
    a: ["같은 회사인지 확인하기 ›", "#/rules"] });
  if (lab.headline == null) out.push({ t: "사람 판정 시작", chip: cst("unknown", `${lab.main_full} / ${lab.main_sources || 30}`),
    d: `정답도는 고정된 출발 공고 ${lab.main_sources || 30}개를 판정해야 나옵니다. 한 번에 출발 공고 하나씩.`, a: ["판정 시작 ›", "#/rating"] });
  out.push({ t: "화면 노출 기록 추가", chip: cst("unknown", "클릭 계산 불가"),
    d: "비슷한 공고 목록이 실제로 보인 순간을 기록해야 클릭률을 셀 수 있습니다. 개인정보 확인이 먼저입니다." });
  if (det.job_dup_pairs) out.push({ t: "사본 공고가 추천 대상에 섞임", chip: cst("warn", "감지기"),
    d: `추천 ${fmt(det.job_dup_pairs)}쌍의 대상이 대표가 아닌 사본(job_dup)입니다. 추천기에서 사본을 빼는 것은 Search·Ranking 몫입니다.`, a: ["규칙·결함 보기 ›", "#/rules"] });
  return out.map((x, i) => `<div class="fix"><div class="fix-no">${i + 1}</div><div class="fix-body">
    <div class="fix-t">${esc(x.t)} ${x.chip}</div><div class="fix-eff" style="-webkit-line-clamp:3">${x.d}</div>
    ${x.a ? `<a class="btn" style="margin-top:12px" href="${x.a[1]}">${esc(x.a[0])}</a>` : ""}</div></div>`).join("");
}
function histSVG(sc) {
  const bins = sc.hist.filter((h) => h.lo >= 0.55 - 1e-9);
  const W = 900, H = 230, L = 44, B = 26, T = 8, R = 24;
  const max = Math.max(...bins.map((b) => b.n), 1);
  const lo = 0.55, hi = 1.0, x = (v) => L + ((v - lo) / (hi - lo)) * (W - L - R);
  const y = (n) => T + (1 - n / max) * (H - T - B);
  const bw = x(lo + sc.step) - x(lo) - 4;
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="점수 분포">
    ${[0, 0.5, 1].map((f) => `<line class="gl" x1="${L}" x2="${W - R}" y1="${y(max * f)}" y2="${y(max * f)}"/><text x="${L - 6}" y="${y(max * f) + 4}" text-anchor="end">${fmt(Math.round(max * f))}</text>`).join("")}
    ${bins.map((b) => `<rect x="${x(b.lo) + 2}" y="${y(b.n)}" width="${bw}" height="${Math.max(H - B - y(b.n), b.n ? 1.5 : 0)}"><title>${b.lo.toFixed(3)}~ ${fmt(b.n)}쌍</title></rect>`).join("")}
    ${[0.55, 0.7, 0.85, 1.0].map((v) => `<text x="${x(v)}" y="${H - 6}" text-anchor="middle">${v.toFixed(2)}</text>`).join("")}
  </svg>`;
}
function hubsTable(hubs, n) {
  return `<table class="tbl"><thead><tr><th>공고</th><th class="n">추천된 횟수</th></tr></thead><tbody>${hubs.slice(0, n).map((h) =>
    `<tr class="click" data-href="#/why/${esc(h.key)}"><td class="ttl"><b>${esc(h.title)}</b><small>${esc(h.company)}</small></td><td class="n">${fmt(h.hits)}회</td></tr>`).join("")}</tbody></table>`;
}
async function pageOverview(args, seq) {
  const s = S.sum || (await loadSummary());
  if (!s) throw new Error("요약을 받지 못했습니다");
  const ago = Math.max(1, Math.round((Date.now() - S.lastOk) / 60000));
  const title = S.offline ? `서버 연결 끊김 — ${ago}분 전 마지막 값` : s.status.title;
  const desc = S.offline ? "python -m servers.recsys.server 가 떠 있는지 확인"
    : `${esc(mdhm(s.cycle_id))} 회차 · ${esc(s.config.model)} · 모집중·임베딩 ${fmt(s.coverage.eligible)}건 · 대기 ${fmt(s.pipeline.job.embed_pending)}`;
  const fix = S.offline ? `<p class="body muted">연결이 돌아오면 다시 셉니다. 아래 값은 ${hm(s.at)} 기준이라 지금과 다를 수 있습니다.</p>` : fixItems(s);
  const sc = s.scores;
  const bottomL = `${mhead("점수 분포", `${fmt(s.pipeline.job.pairs)}쌍 · ${sc.step} 간격 · 지난 회차 비교는 2회차부터`)}<div class="hist">${histSVG(sc)}</div>
    <div class="hint" style="margin-top:8px">1위 중앙값 ${sc.top1_p50?.toFixed(3)} · 0.90 이상 ${fmt(sc.ge_090)}쌍</div>`;
  const bottomR = `${mhead("가장 많이 추천된 공고", "누르면 그 공고의 추천을 봅니다")}${hubsTable(s.concentration.hubs, 5)}`;
  const bottom = MOBILE()
    ? fold("점수 분포 · 많이 추천된 공고", `${fmt(s.pipeline.job.pairs)}쌍 분포와 상위 5개 공고`, `<div>${bottomL}</div><div style="margin-top:24px">${bottomR}</div>`)
    : `<div class="row c64"><section class="panel">${bottomL}</section><section class="panel">${bottomR}</section></div>`;
  if (!main(phead(title, desc, MOBILE() ? "" : `<a class="btn" href="#/cycles">회차 비교 ›</a>`) + kpiBand(s) +
    `<div class="row c56">
      <section class="panel">${mhead("한 바퀴", "줄을 누르면 그 단계 탭으로")}<div>${stageRows(s)}</div></section>
      <section class="panel m-first">${mhead("먼저 고칠 것")}<div id="ovFix">${fix}</div></section>
    </div>` + bottom, seq)) return;
  if (s.rules.detectors.same_name_companies && !S.offline) {
    api("/api/rules/companies").then((d) => {
      const x = d.items[0], el = $("fixEx");
      if (x && el) el.textContent = `${x.n1} ↔ ${x.n2}`;
    }).catch(() => {});
  }
}

// ── ② 공고 점수 보기 ─────────────────────────────────────────────────
function whyHead(d, aKey) {
  const desc = d ? `${esc(d.a.key)} → ${d.stored ? `추천 ${d.rank}위` : "추천 아님"} · ${esc(mdhm(d.cycle_id))} 회차` : "공고 id · site-pid(예: wanted-291584) · 공고 url 로 찾습니다";
  const right = `<div class="pacts"><form class="search" id="whyForm"><input id="whyQ" placeholder="공고 찾기 (wanted-291584)" value="${esc(aKey || "")}" aria-label="공고 찾기"></form>
    ${d ? `<button class="btn" id="copyLink" type="button">링크 복사</button><a class="btn" href="#/rating">사람 판정 하기</a>` : ""}</div>`;
  return phead("공고 점수 보기", desc, right);
}
function jobCard(side, j, d) {
  const lab = side === "A" ? `A 출발 공고 · ${esc(j.key)}` : `B ${d.stored ? `추천 ${d.rank}위` : "후보"} · ${esc(j.key.replace("-", " "))}`;
  const pick = side === "B" && d.recs.length ? `<span class="recpick" aria-label="추천 고르기">${d.recs.map((r) =>
    `<a href="#/why/${esc(d.a.key)}/${esc(r.key)}" class="${r.key === j.key ? "on" : ""}" title="${esc(r.title)}">${r.rank}</a>`).join("")}</span>` : "";
  const meta = [j.company, j.career, j.location, (j.roles || []).join(", "), j.status === "active" ? "모집중" : "마감"].filter(Boolean).join(" · ");
  return `<section class="panel jcard"><div class="j-lab"><span>${lab}</span>${pick}</div>
    <div class="j-t"><a href="${esc(j.url)}" target="_blank" rel="noopener">${esc(j.title)}</a></div><div class="j-m">${esc(meta)}</div></section>`;
}
function pairKpis(d) {
  const det = d.detectors || [];
  return `<div class="panel kpis">` +
    kpi({ lab: "점수", val: d.score != null ? d.score.toFixed(3) : "없음", chip: cst(d.score >= 0.55 && d.score < 0.985 ? "ok" : "bad", `0.55 ~ 0.985 ${d.score >= 0.55 && d.score < 0.985 ? "안" : "밖"}`),
      sub: "두 공고 글 전체를 한 번에 비교한 코사인 하나", subm: "코사인 하나" }) +
    kpi({ lab: "서버 순위", val: d.rank ? String(d.rank) : "없음", unit: d.rank ? ` 위 / ${d.top_k}` : "", chip: d.rank ? cst("ok", `상위 ${d.top_k} 안`) : cst("warn", "추천에 없음"), sub: "화면 순위 기록 없음" }) +
    kpi({ lab: "규칙", val: String(d.rules_pass), unit: ` / ${d.rules_total} 통과`, chip: d.rules_pass === d.rules_total ? cst("ok", "모두 통과") : cst("bad", "규칙이 뺌"), sub: "서버 SQL 순서" }) +
    kpi({ lab: "감지기", val: String(det.length), unit: " 개", valCls: det.length ? "bad" : "",
      chip: det.length ? cst("bad", det[0].replace("(표기만 다름)", "")) : cst("ok", "걸린 것 없음"), sub: "추천기 규칙 아님" }) + `</div>`;
}
function checklistHTML(d) {
  return `${mhead("사람 기준 비교", "속성 비교 — 모델이 쓴 이유는 아님")}<ul class="chk">${d.checklist.map((c) =>
    `<li><span class="ck ${c.ok === false ? "no" : ""}">${c.ok === true ? "✓" : c.ok === false ? "✕" : "?"}</span><span class="kk">${esc(c.k)}</span><span>${esc(c.v)}</span></li>`).join("")}</ul>
    <div class="hint">회사 표기는 오른쪽 감지기에서 따로 봅니다</div>`;
}
function rulesHTML(d, s) {
  const li = d.rules.map((r) => {
    const cls = r.ok === true ? "done" : r.ok === false ? "no" : "unk";
    return `<li class="${cls}"><span class="st-name">${esc(r.name)}</span><span class="st-state">${esc(r.state)}</span></li>`;
  }).join("");
  const det = d.detectors || [];
  const ds = s ? s.rules.detectors : null;
  return `${mhead("규칙 통과 순서", "서버 SQL 순서 그대로")}<ol class="stepper rl">${li}</ol>
    <div class="detbox"><span class="hint">감지기 — 추천기가 적용한 규칙 아님</span>
      ${det.length ? det.map((x) => cst("bad", x)).join("") : cst("ok", "걸린 것 없음")}
      ${ds ? `<div><a href="#/rules">같은 감지 ${fmt(ds.same_name_pairs)}쌍 · 회사 ${fmt(ds.same_name_companies)}쌍 보기 ›</a></div>` : ""}</div>`;
}
function funnelHTML(d) {
  const f = d.funnel;
  const rows = [
    ["이웃 상위 100", f.pool, "HNSW 후보 그대로"],
    ["모집중", f.active, `마감 ${f.pool - f.active} 빠짐`],
    ["점수 0.55 이상 · 0.985 미만", f.band, `빠짐 ${f.active - f.band}`],
    ["다른 회사 계열", f.other_group, `빠짐 ${f.band - f.other_group}`],
    ["회사 상한 2개", f.cap, `빠짐 ${f.other_group - f.cap}`],
    ["추천", f.stored, `순위 밖 ${Math.max(f.cap - f.top, 0)} 빠짐${f.stored !== f.top ? ` · 지금 다시 고르면 ${f.top}` : ""}`],
    ["화면에 보임", "?", "노출 기록 없음"],
  ];
  return `${mhead("후보에서 추천까지", "서버가 거른 순서 · 후보는 지금 상태로 다시 거름")}` +
    rows.map((r) => `<div class="fun"><span>${esc(r[0])}</span><span class="n">${esc(r[1])}</span><span class="f-d">${esc(r[2])}</span></div>`).join("");
}
const TOK = /[\p{L}\p{N}][\p{L}\p{N}+#.]*/gu;
function tokens(t) { return (t.toLowerCase().match(TOK) || []).filter((w) => w.length >= 2); }
function markText(t, other, cut, truncated) {
  const share = new Set(tokens(other));
  const safe = (s) => {   // 두 글에 다 있는 낱말만 밑줄, 나머지는 이스케이프
    let out = "", last = 0;
    s.replace(TOK, (w, i) => { out += esc(s.slice(last, i)); out += w.length >= 2 && share.has(w.toLowerCase()) ? `<u>${esc(w)}</u>` : esc(w); last = i + w.length; return w; });
    return out + esc(s.slice(last));
  };
  if (!truncated) return safe(t);
  return safe(t.slice(0, cut)) + `<span class="cutline">여기부터 잘려서 점수에 안 들어감</span><span class="tail">${esc(t.slice(cut))}</span>`;
}
function textHTML(d) {
  const a = d.text.a, b = d.text.b;
  return `<div class="hint">밑줄 = 두 글에 다 있는 낱말 · ${fmt(2000)}자에서 자릅니다</div><div class="textcols">
    <div><div class="subhead" style="margin-top:12px">A · ${fmt(a.chars)}자</div><div class="mtext">${markText(a.text, b.text, a.cut, a.truncated)}</div></div>
    <div><div class="subhead" style="margin-top:12px">B · ${fmt(b.chars)}자</div><div class="mtext">${markText(b.text, a.text, b.cut, b.truncated)}</div></div></div>`;
}
const WHY_ORDER = ["추천", "순위 밖", "회사 상한", "같은 회사 계열", "점수", "중복", "마감"];
function candTable(d) {
  const grp = (w) => WHY_ORDER.find((g) => w.startsWith(g)) || w;
  const rows = [...d.neighbors].sort((x, y) => WHY_ORDER.indexOf(grp(x.why)) - WHY_ORDER.indexOf(grp(y.why)) || y.score - x.score);
  let last = "";
  const body = rows.map((n, i) => {
    const g = grp(n.why);
    const head = g !== last ? `<tr class="grp"><td colspan="5">${esc(g === "추천" ? "추천됨(지금 다시 고르면)" : g)} · ${rows.filter((r) => grp(r.why) === g).length}개</td></tr>` : "";
    last = g;
    return head + `<tr class="click" data-href="#/why/${esc(d.a.key)}/${esc(n.key)}"><td class="ttl"><b>${esc(n.title)}</b><small>${esc(n.company)}${n.stored_rank ? ` · 저장 추천 ${n.stored_rank}위` : ""}</small></td>
      <td class="n">${n.score.toFixed(3)}</td><td>${esc(n.why)}</td><td>${n.detectors.map((x) => cst("bad", x)).join(" ") || '<span class="muted">없음</span>'}</td></tr>`;
  }).join("");
  return `<div class="hint">${esc(d.note)}</div><div class="tablewrap"><table class="tbl" style="margin-top:8px"><thead><tr><th>공고</th><th class="n">점수</th><th>멈춘 단계</th><th>감지기(규칙 아님)</th></tr></thead><tbody>${body}</tbody></table></div>`;
}
function diagHTML(d, res) {
  const solo = res && res.solo && res.solo.length
    ? `<table class="tbl fit"><thead><tr><th>항목끼리</th><th class="n">코사인</th></tr></thead><tbody>${res.solo.map((x) => `<tr><td>${esc(x.label)}</td><td class="n">${x.cos.toFixed(3)}</td></tr>`).join("")}</tbody></table><div class="hint" style="margin-top:8px">항목만 따로 임베딩해 잰 값 — 합이 아니고 점수의 몫도 아닙니다</div>`
    : `<p class="body muted">'다시 계산해서 보기'를 돌리면 항목끼리 비슷한 정도가 채워집니다.</p>`;
  const labs = d.labels.length ? `<table class="tbl fit"><thead><tr><th>판정자</th><th>판정</th><th>종류</th><th>시각</th></tr></thead><tbody>${d.labels.map((l) =>
    `<tr><td>${esc(l.judge)}</td><td>${l.kind === "reason" ? esc(l.reason_code) : l.cannot_judge ? "판단 불가" : esc(l.grade ?? l.legacy_verdict)}</td><td>${esc(l.kind || "grade")} · ${esc(l.pass || "")}</td><td>${esc(mdhm(l.judged_at))}</td></tr>`).join("")}</tbody></table>`
    : `<p class="body muted">이 쌍의 판정 기록 없음</p>`;
  const raw = { ...d }; delete raw.neighbors; delete raw.text;
  return `<div class="subhead">항목끼리 비슷한 정도</div>${solo}<div class="subhead" style="margin-top:20px">이 쌍의 판정 기록</div>${labs}
    <div class="subhead" style="margin-top:20px">원본 JSON</div><pre class="raw">${esc(JSON.stringify(raw, null, 1))}</pre>`;
}

// 무엇이 점수를 움직였나 — 단계 줄이 막대 줄이다(진행 중에는 단계 순서, 끝나면 Δ 순)
function ablRowVal(st) {
  const r = st.result;
  if (st.status === "queued") return { v: "대기", w: 0 };
  if (st.status === "running") return { v: "계산 중…", w: 0 };
  if (st.status === "failed") return { v: `■ ${st.note}${st.next ? ` → ${st.next}` : ""}`, w: 0 };
  if (st.status === "skipped") return { v: st.note.split(" — ")[0], w: 0 };
  if (st.key === "fidelity") return { v: `${r.recomputed.toFixed(3)} · 차이 ${Math.abs(r.diff).toFixed(3)} ✓`, w: 0 };
  if (st.key === "diag") return { v: st.note || "끝", w: 0 };
  if (r.absent) return { v: "효과 없음 · 두 공고 모두 없음", w: 0 };
  if (Math.abs(r.delta) < 0.01) return { v: `효과 없음 (Δ < 0.01)`, w: 0 };
  return { v: `→ ${r.score.toFixed(3)} · ${sgn(r.delta)}`, w: Math.abs(r.delta) };
}
function ablHTML(d) {
  const job = S.ablJob && S.ablJob.meta && S.ablJob.meta.a === d.a.key && S.ablJob.meta.b === d.b.key ? S.ablJob : null;
  const res = d.cached || (job && job.state === "done" && job.result && job.result.state === "done" ? job.result : null);
  const oll = S.oll;
  const nE = d.n_embed + 2 * d.fields.filter((f) => f.a && f.b).length;
  let btn, line, list, cap = "막대 = 그 항목을 글에서 뺐을 때 줄어든 양. 더해도 " + (d.score ?? 0).toFixed(3) + "이 되지 않습니다.";
  if (res && !(job && job.state === "running")) {
    const rows = [...res.rows];
    const mask = rows.find((r) => r.key === "mask");
    const rest = rows.filter((r) => r.key !== "mask").sort((x, y) => (x.absent || Math.abs(x.delta) < 0.01) - (y.absent || Math.abs(y.delta) < 0.01) || x.delta - y.delta);
    const scale = Math.max(0.08, ...rows.map((r) => Math.abs(r.delta))) * 1.1;
    const one = (r, pin) => {
      const v = ablRowVal({ status: "done", key: r.key, result: r });
      return `<li class="${pin ? "pin" : ""}"><span class="ab-n">${esc(r.label)}</span><div class="bar"><span style="width:${(v.w / scale) * 100}%;${r.delta > 0 ? "opacity:.45" : ""}"></span></div><span class="ab-v ${v.w ? "" : "muted"}">${esc(pin ? `${d.score.toFixed(3)} → ${r.score.toFixed(3)} · ${sgn(r.delta)}` : v.v)}</span></li>`;
    };
    const f = res.fidelity;
    btn = `<button class="btn" type="button" disabled>${d.cached ? "저장된 결과" : "계산 끝"} · ${esc(hm(res.at))}</button>`;
    line = `<div class="abl-line">확인 · 다시 계산 ${f.recomputed.toFixed(3)} · 저장값 ${f.stored.toFixed(3)} · 차이 ${Math.abs(f.diff).toFixed(3)} ✓ 설명 유효</div>`;
    list = `<ul class="abl final">${mask ? one(mask, true) : ""}${rest.map((r) => one(r, false)).join("")}</ul>`;
    cap += ` 임베딩 ${res.n_embed}번 · ${res.took_s}초 걸림 · ${hm(res.at)} 계산`;
  } else if (job) {
    const done = job.steps.filter((s) => s.status === "done" && s.result && s.result.delta != null);
    const scale = Math.max(0.08, ...done.map((s) => Math.abs(s.result.delta))) * 1.1;
    const running = job.state === "running";
    btn = running ? `<button class="btn" type="button" id="ablCancel">멈추기</button>`
      : `<button class="btn" type="button" id="ablRun">다시 시도 · 임베딩 ${nE}번</button>`;
    const fid = job.steps[0];
    line = running
      ? `<div class="progline" style="margin:-4px 0 16px"><span>${job.finished} / ${job.n} 단계 · 임베딩 ${job.meta.n_embed}번 중${job.eta_s != null ? ` · 남은 시간 약 ${Math.ceil(job.eta_s)}초` : ""}</span><span class="lp-bar"><i style="width:${(job.finished / job.n) * 100}%"></i></span><span>${job.elapsed}초</span></div>`
      : fid.status === "failed" ? `<div class="abl-line bad">■ ${esc(fid.note)}${fid.next ? ` — ${esc(fid.next)}` : ""}</div>`
      : job.state === "cancelled" ? `<div class="abl-line">멈춤 — ${job.finished} / ${job.n} 단계까지 계산했습니다</div>`
      : `<div class="abl-line bad">■ ${esc(job.error || "계산 실패")}</div>`;
    list = `<ul class="abl">${job.steps.map((st) => {
      const v = ablRowVal(st);
      const t = st.elapsed != null && st.status === "done" ? ` · ${st.elapsed}초` : "";
      return `<li class="${st.status}"><span class="ab-n">${esc(st.label.replace(" — 저장 벡터 재계산·비교", "").replace("진단 — ", ""))}</span><div class="bar"><span style="width:${(v.w / scale) * 100}%"></span></div><span class="ab-v" title="${esc(v.v)}">${esc(v.v + t)}</span></li>`;
    }).join("")}</ul>`;
  } else {
    const blocked = oll && (!oll.up || oll.busy);
    btn = `<button class="btn" type="button" id="ablRun">다시 계산해서 보기 · 임베딩 ${nE}번</button>`;
    line = blocked ? `<div class="abl-line">${esc(oll.reason)}이라 지금은 계산하지 않음 — ${esc(oll.next || "")}</div>`
      : `<div class="abl-line">누르면 Ollama(${esc(S.sum?.config.model || "bge-m3")})로 ${nE}번 임베딩합니다${d.last_took_s ? ` · 지난번 ${d.last_took_s}초 걸림` : " · 처음 재는 시간은 기록되어 다음부터 보입니다"}</div>`;
    list = `<ul class="abl final">${[{ label: "회사 이름 가림", pin: 1 }, ...d.fields.map((f) => ({ label: `${f.label} 빼고` }))].map((r) =>
      `<li class="${r.pin ? "pin" : ""}"><span class="ab-n">${esc(r.label)}</span><div class="bar"><span style="width:0"></span></div><span class="ab-v muted">계산 전</span></li>`).join("")}</ul>`;
  }
  return `<div class="mhead"><h3>무엇이 점수를 움직였나</h3><span style="margin-left:auto">${btn}</span></div>${line}${list}<div class="abl-cap">${esc(cap)}</div>`;
}
function paintAbl() {
  const el = $("ablBody");
  if (el && S.why) el.innerHTML = ablHTML(S.why);
  const diag = $("diagBody");
  const res = S.why && (S.why.cached || (S.ablJob && S.ablJob.result && S.ablJob.result.state === "done" ? S.ablJob.result : null));
  if (diag && res) diag.innerHTML = diagHTML(S.why, res);
}
async function runAbl() {
  const d = S.why;
  try {
    const r = await post("/api/explain/run", { a: d.a.key, b: d.b.key });
    if (r.cached) { d.cached = r.cached; paintAbl(); return; }
    S.ablJob = r.job; paintAbl(); pollJobs(true);
  } catch (e) {
    if (e.data && e.data.busy) { S.ablJob = null; alertLine(`다른 쌍을 계산 중입니다(${e.data.busy.title}) — 작업 판에서 보거나 멈춘 뒤 다시`); openPanel(true); }
    else alertLine(e.message);
  }
}
function alertLine(msg) {
  const el = $("ablBody");
  if (el) el.querySelector(".abl-line, .progline")?.insertAdjacentHTML("afterend", `<div class="banner warn">${esc(msg)}</div>`);
}

function whyLayout(d, s) {
  const banners = d.banners.map((b) => `<div class="banner ${b.level}"><b>${b.level === "bad" ? "■" : "!"} ${esc(b.t)}</b>&nbsp; ${esc(b.d)}</div>`).join("") +
    `<div id="ollBanner"></div>`;
  const strip = `<div class="row c66 ab-strip">${jobCard("A", d.a, d)}${jobCard("B", d.b, d)}</div>`;
  return { banners, strip };
}
async function pageWhy(args, seq) {
  const [a, b] = args;
  if (!a) {
    const s = S.sum || (await loadSummary());
    const ex = s ? s.concentration.hubs.slice(0, 5) : [];
    main(whyHead(null, "") + `<div class="panel empty">${mhead("어느 공고를 볼까요")}
      <p class="body">공고 하나를 넣으면 저장된 추천 1위와의 점수를 풉니다 — 규칙 통과 순서, 감지기, 사람 기준 비교, 항목 빼기 실험.</p>
      <p class="muted">예: <a class="linkbtn" href="#/why/wanted-291584">wanted-291584</a> (데이블 — 표기만 다른 같은 회사가 1위)</p>
      ${ex.length ? `<div class="subhead" style="margin-top:20px">많이 추천된 공고에서 시작</div>${hubsTable(ex, 5)}` : ""}</div>`, seq);
    bindWhyForm();
    return;
  }
  main(whyHead(null, a) + `<div class="panel"><p class="body muted">${esc(a)} 를 불러오는 중…</p></div>`, seq);
  bindWhyForm();
  let d;
  try {
    d = await api(`/api/explain?a=${encodeURIComponent(a)}${b ? `&b=${encodeURIComponent(b)}` : ""}`);
  } catch (e) {
    main(whyHead(null, a) + `<div class="panel empty">${cst("unknown", e.status === 400 ? "공고 없음" : "응답 없음")}<p>${esc(e.message)}</p></div>`, seq);
    bindWhyForm();
    return;
  }
  if (seq !== renderSeq) return;
  if (d.error) { main(whyHead(null, a) + `<div class="panel empty">${cst("unknown", d.error)}</div>`, seq); bindWhyForm(); return; }
  S.why = d;
  if (!S.ablJob || S.ablJob.meta.a !== d.a.key || S.ablJob.meta.b !== d.b.key) {
    S.ablJob = S.jobs.find((j) => j.kind === "ablation" && j.meta.a === d.a.key && j.meta.b === d.b.key) || null;
  }
  const s = S.sum;
  const { banners, strip } = whyLayout(d, s);
  main(whyHead(d, d.a.key) + `<div class="whywrap">${banners}${strip}<div class="w-k">${pairKpis(d)}</div>
    <div class="row c75 w-1"><section class="panel">${checklistHTML(d)}</section><section class="panel">${rulesHTML(d, s)}</section></div>
    <div class="row c75 w-2"><section class="panel" id="ablBody"></section><section class="panel w-fun">${funnelHTML(d)}</section></div>
    <div class="w-f">${fold("모델이 본 글", `A ${fmt(d.text.a.chars)}자 · B ${fmt(d.text.b.chars)}자 · ${d.text.a.truncated || d.text.b.truncated ? "2,000자 넘는 쪽은 잘린 곳 표시" : "2,000자 안이라 잘린 곳 없음"}`, textHTML(d))}
    ${fold(`후보 ${d.neighbors.length}개 표 보기`, "공고 이름 · 회사 · 점수 · 멈춘 단계별로 묶음", candTable(d))}
    ${fold("진단용", "항목끼리 비슷한 정도(합이 아님) · 원본 JSON · 이 쌍의 판정 기록", `<div id="diagBody">${diagHTML(d, d.cached)}</div>`)}</div></div>`, seq);
  bindWhyForm();
  paintAbl();
  $("copyLink")?.addEventListener("click", async (ev) => {
    const url = `${location.origin}/#/why/${d.a.key}/${d.b.key}`;
    try { await navigator.clipboard.writeText(url); ev.target.textContent = "복사됨"; } catch (_) { ev.target.textContent = url; }
  });
  checkOllama();
}
async function checkOllama() {
  try {
    S.oll = await api("/api/ollama");
    const el = $("ollBanner");
    if (el && S.oll && (!S.oll.up || S.oll.busy) && !(S.why && S.why.cached)) {
      el.innerHTML = `<div class="banner warn"><b>! ${S.oll.up ? "Ollama 사용 중" : "Ollama 못 씀"}</b>&nbsp; ${esc(S.oll.reason)}이라 다시 계산을 미룹니다 — ${esc(S.oll.next || "")}</div>`;
    }
    if (!S.ablJob) paintAbl();
  } catch (_) {}
}
function bindWhyForm() {
  $("whyForm")?.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const q = $("whyQ").value.trim();
    if (q) location.hash = `#/why/${encodeURIComponent(q)}`;
  });
}

// ── ③ 규칙·결함 ─────────────────────────────────────────────────────
async function pageRules(args, seq) {
  const s = S.sum || (await loadSummary());
  const ru = s.rules, inv = ru.invariants, det = ru.detectors, fr = ru.freshness;
  const invN = Object.values(inv).reduce((a, b) => a + b, 0);
  const tbl = (rows) => `<table class="tbl"><tbody>${rows.map((r) => `<tr><td>${esc(r[0])}<small>${esc(r[3] || "")}</small></td><td class="n">${fmt(r[1])}</td><td style="width:1%">${r[2]}</td></tr>`).join("")}</tbody></table>`;
  const zero = (n) => (n ? cst("bad", "0 이어야 함") : cst("ok", "0"));
  main(phead("규칙·결함", "추천기 규칙(0 이어야 함) · 감지기(추천기 규칙이 아님) · 신선도(계산 뒤 마감)") +
    `<div class="panel kpis">` +
    kpi({ lab: "불변 규칙 위반", val: String(invN), unit: " 쌍", valCls: invN ? "bad" : "", chip: zero(invN), sub: "같은 계열 · 회사 상한 · 점수 띠" }) +
    kpi({ lab: "표기만 다른 같은 회사", val: fmt(det.same_name_companies), unit: " 회사 쌍", valCls: det.same_name_companies ? "bad" : "", chip: det.same_name_companies ? cst("bad", "감지기 걸림") : cst("ok", "없음"), sub: `추천 ${fmt(det.same_name_pairs)}쌍`, subm: `추천 ${fmt(det.same_name_pairs)}쌍` }) +
    kpi({ lab: "사본 공고 추천(job_dup)", val: fmt(det.job_dup_pairs), unit: " 쌍", chip: det.job_dup_pairs ? cst("warn", "감지기 걸림") : cst("ok", "없음"), sub: `대상이 사본 ${fmt(det.job_dup_target_copy)} · 같은 공고 ${fmt(det.job_dup_same_posting)}`, subm: "대상이 대표가 아닌 사본" }) +
    kpi({ lab: "마감된 추천 대상", val: fmt(fr.closed_target), unit: " 쌍", chip: (fr.closed_target_rate || 0) > 0.02 ? cst("warn", "2% 넘음") : cst("ok", "정상"), sub: `${((fr.closed_target_rate || 0) * 100).toFixed(2)}% · 계산 ${s.pipeline.job.computed_age_h}시간 전`, subm: "계산 뒤 마감 — 규칙 버그 아님" }) +
    `</div><div class="row c75"><section class="panel">${mhead("표기만 다른 같은 회사 — 사람 확인", "같음으로 확인된 쌍만 회사 합치기(데이터 담당)로 넘깁니다 · 점수는 보이지 않음")}
      <div class="rate-bar" style="margin-bottom:12px"><span class="hint">판정자</span><input class="judge" id="judgeIn" value="${esc(S.judge)}" placeholder="이름" maxlength="40"></div>
      <div id="compTable"><p class="body muted">불러오는 중…</p></div></section>
      <div class="col"><section class="panel">${mhead("불변 규칙", "추천기 SQL 이 지켜야 하는 것")}${tbl([["같은 회사 계열", inv.same_group, zero(inv.same_group), "원래 공고와 같은 계열"], ["회사 상한 넘음", inv.over_company_cap, zero(inv.over_company_cap), `한 계열 ${s.config.max_per_company}개까지`], ["점수 띠 밖", inv.out_of_band, zero(inv.out_of_band), `${s.config.min_score} 이상 · ${s.config.dup_score} 미만`]])}</section>
      <section class="panel">${mhead("감지기", "추천기 규칙이 아님")}${tbl([["표기만 다른 같은 회사", det.same_name_pairs, det.same_name_pairs ? cst("bad", "걸림") : cst("ok", "없음"), `회사 ${fmt(det.same_name_companies)}쌍`], ["사본 공고(job_dup)", det.job_dup_pairs, det.job_dup_pairs ? cst("warn", "걸림") : cst("ok", "없음"), "대상이 대표가 아닌 사본이거나 같은 공고"]])}</section>
      <section class="panel">${mhead("신선도", "계산 뒤에 생긴 낡음")}${tbl([["마감된 추천 대상", fr.closed_target, cst("ok", `${((fr.closed_target_rate || 0) * 100).toFixed(2)}%`), "마감 재확인이 10분마다 돈다"], ["마감된 출발 공고", fr.closed_source, cst("ok", "참고"), "화면에 안 뜸"], ["임베딩 대기", s.pipeline.job.embed_pending, cst("ok", "참고"), "글이 바뀐 공고"]])}</section></div></div>`, seq);
  $("judgeIn").addEventListener("change", (e) => { S.judge = e.target.value.trim(); store.set("recsys-judge", S.judge); });
  const d = await api("/api/rules/companies");
  const el = $("compTable");
  if (!el) return;
  const ANS = { same: "같음", different: "다름", unknown: "모름" };
  el.innerHTML = `<div class="tablewrap"><table class="tbl comp"><thead><tr><th>회사 A</th><th>회사 B · 예시</th><th class="n">추천 쌍</th><th>판정</th></tr></thead><tbody>${d.items.map((x) =>
    `<tr data-a="${x.c1}" data-b="${x.c2}"><td>${esc(x.n1)}</td><td>${esc(x.n2)}<small><a class="linkbtn" href="#/why/${esc(x.ex_src)}/${esc(x.ex_rec)}" title="${esc(x.ex_src)}">예시 ${esc(x.ex_src)} ›</a></small></td><td class="n">${fmt(x.pairs)}</td>
     <td><span class="ansrow">${Object.entries(ANS).map(([k, v]) => `<button class="btn sm ${x.answer === k ? "sel2" : ""}" data-ans="${k}" type="button">${v}</button>`).join("")}<span class="saved"></span></span></td></tr>`).join("")}</tbody></table></div>`;
  el.querySelectorAll("button[data-ans]").forEach((bt) => bt.addEventListener("click", async () => {
    const tr = bt.closest("tr"), sv = tr.querySelector(".saved");
    S.judge = $("judgeIn").value.trim(); store.set("recsys-judge", S.judge);
    if (!S.judge) { $("judgeIn").classList.add("need"); $("judgeIn").focus(); return; }
    sv.textContent = " 저장 중…";
    try {
      const r = await post("/api/label", { task: "company_identity", company_a: +tr.dataset.a, company_b: +tr.dataset.b, answer: bt.dataset.ans, judge: S.judge });
      tr.querySelectorAll("button[data-ans]").forEach((x) => x.classList.toggle("sel2", x === bt));
      sv.textContent = ` 저장됨 ${hm(r.judged_at)}`;
    } catch (e) { sv.textContent = ` ■ ${e.message}`; }
  }));
}

// ── ④ 쏠림 ──────────────────────────────────────────────────────────
async function pageConc(args, seq) {
  const s = S.sum || (await loadSummary());
  const c = s.concentration, rm = s.role_match, ar = s.status.areas.concentration;
  const maxD = Math.max(...c.dist.map((x) => x.n), 1);
  main(phead("쏠림", `대상 = 모집중 ∩ 임베딩 ${fmt(c.targets)}개 · 추천 0회 공고 포함`) +
    `<div class="panel kpis">` +
    kpi({ lab: "한 공고 최대 추천", val: fmt(c.max_hits), unit: " 회", chip: areaChip(ar), sub: `중앙값 ${c.p50}회 · 상위 1% 경계 ${Math.round(c.p99)}회` }) +
    kpi({ lab: "지니(0회 포함)", val: c.gini?.toFixed(3), chip: cst("ok", "비교는 2회차부터"), sub: "0 = 고르게 · 1 = 몇 개가 독차지", subm: "0 = 고르게 · 1 = 독차지" }) +
    kpi({ lab: "카탈로그 커버리지", val: pct(c.coverage), unit: " %", chip: cst("ok", "참고"), sub: `한 번이라도 추천된 공고 ${fmt(c.hit)}개` }) +
    kpi({ lab: "상위 1% 공고의 몫", val: pct(c.top1pct_share), unit: " %", chip: cst("ok", "참고"), sub: "전체 추천 중 상위 1% 공고가 받은 몫", subm: "상위 1% 공고가 받은 몫" }) +
    `</div><div class="row c75"><section class="panel">${mhead("추천된 횟수 분포", "공고 수 · 0회 포함")}<div class="health">${c.dist.map((x) =>
      `<div class="hrow"><span class="hk">${esc(x.lab)}</span><div class="bar"><span style="width:${(x.n / maxD) * 100}%"></span></div><span class="hv" style="width:64px">${fmt(x.n)}</span></div>`).join("")}</div></section>
      <section class="panel">${mhead("회사 쏠림", "추천 대상으로 가장 많이 뜬 회사")}<table class="tbl"><tbody>${c.top_companies.map((x) => `<tr><td>${esc(x.company)}</td><td class="n">${fmt(x.n)}회</td></tr>`).join("")}</tbody></table></section></div>
    <div class="row c75"><section class="panel">${mhead("가장 많이 추천된 공고", "누르면 그 공고의 추천을 봅니다")}${hubsTable(c.hubs, 10)}</section>
      <section class="panel">${mhead("진단", "상태 판정에 안 쓰는 값")}<table class="tbl"><tbody>
        <tr><td>직군 일치<small>추천 쌍 중 직군이 하나라도 겹치는 비율</small></td><td class="n">${rm.rate != null ? pct(rm.rate) + "%" : "계산 전"}</td></tr>
        <tr><td>무작위 쌍 기준선<small>${rm.baseline != null ? `모집중 공고 무작위 ${fmt(rm.baseline_n)}쌍(시드 고정)` : "기준선 미측정"}</small></td><td class="n">${rm.baseline != null ? pct(rm.baseline) + "%" : "미측정"}</td></tr>
        <tr><td>기준선 대비<small>직군 일치 ÷ 기준선</small></td><td class="n">${rm.lift != null ? rm.lift + "배" : "기준선 미측정"}</td></tr>
        ${s.scores.by_rank.map((r) => `<tr><td>${r.rank}위 점수<small>p10 · p50 · p90</small></td><td class="n">${r.p10.toFixed(3)} · ${r.p50.toFixed(3)} · ${r.p90.toFixed(3)}</td></tr>`).join("")}
      </tbody></table></section></div>`, seq);
}

// ── ⑤ 정답도 ────────────────────────────────────────────────────────
async function pageAcc(args, seq) {
  const s = S.sum || (await loadSummary());
  const L = await api("/api/labels");
  const sm = L.summary, on = s.online;
  const graded = sm.first_pass > 0;
  const bands = sm.main_full > 0
    ? `<table class="tbl fit"><thead><tr><th>구간</th><th class="n">출발 공고</th><th class="n">판정 끝</th><th class="n">상위 5개 중 쓸 만함</th><th class="n">95% 구간</th></tr></thead><tbody>${sm.by_band.map((b) =>
        `<tr><td>${esc(b.label)}</td><td class="n">${b.sources}</td><td class="n">${b.full}</td><td class="n">${b.precision != null ? pct(b.precision) + "%" : "판정 전"}</td><td class="n">${b.ci ? `${pct(b.ci[0])}~${pct(b.ci[1])}%` : "2개 이상부터"}</td></tr>`).join("")}</tbody></table>
       <p class="hint" style="margin-top:12px">${esc(sm.precision_note)} · 전체 한 숫자는 구간마다 8개 이상 끝나야 냅니다</p>`
    : `<div class="empty"><p class="body">판정이 ${sm.first_pass}건이라 표를 만들 수 없습니다.</p><p class="muted">세트 ${esc(sm.set_version || "v1")} = 출발 공고 ${sm.main_sources || 30}개 + 보고용 5개, 1위 점수 구간별로 고르고 seed를 고정했습니다.</p>
       <a class="btn" href="#/rating">판정 시작 · 출발 공고 ${Math.min(sm.main_full + 1, sm.main_sources || 30)} / ${sm.main_sources || 30} ›</a></div>`;
  const dis = sm.disagree.length
    ? `<section class="panel">${mhead("점수와 판정이 엇갈린 쌍", "점수 0.85 이상인데 판정 1 이하 · 0.65 미만인데 판정 3")}<table class="tbl"><thead><tr><th>쌍</th><th class="n">점수</th><th class="n">판정</th><th>판정자</th></tr></thead><tbody>${sm.disagree.map((x) =>
        `<tr class="click" data-href="#/why/${x.source_job}/${x.cand_job}"><td>${x.source_job} → ${x.cand_job}</td><td class="n">${x.score.toFixed(3)}</td><td class="n">${x.grade}</td><td>${esc(x.judge)}</td></tr>`).join("")}</tbody></table></section>` : "";
  main(phead("정답도", `사람 판정 · 클릭 · 점수와 판정이 엇갈린 쌍 · <a class="linkbtn" href="/guideline" target="_blank">판정 가이드 v0.1 ↗</a>`) +
    `<div class="panel kpis">` +
    kpi({ lab: "판정한 출발 공고", val: String(sm.main_full), unit: ` / ${sm.main_sources || 30}`, chip: sm.main_full >= (sm.main_sources || 30) ? cst("ok", "다 판정함") : cst("unknown", "데이터 없음"), sub: `${sm.main_sources || 30}개를 다 판정해야 정답도가 나옴 · 쌍 ${sm.main_pairs_done}/${sm.main_pairs}`, subm: "다 판정해야 정답도가 나옴" }) +
    kpi({ lab: "상위 5개 중 쓸 만한 비율", val: sm.headline != null ? pct(sm.headline) : "계산 전", unit: sm.headline != null ? " %" : "", chip: sm.headline != null ? cst("ok", "예비") : cst("unknown", "데이터 없음"), sub: "다 판정한 출발 공고만 셈 · 판정 2 이상" }) +
    kpi({ lab: "엇갈린 쌍", val: String(sm.disagree.length), unit: " 쌍", chip: graded ? (sm.disagree.length ? cst("warn", "확인") : cst("ok", "없음")) : cst("unknown", "판정 뒤에 보임"), sub: "점수 높고 판정 1 이하 · 또는 반대" }) +
    kpi({ lab: "화면 노출당 클릭", val: "계산 불가", chip: cst("unknown", "노출 기록 없음"), sub: `${on.detail_click_lb_label} ${on.detail_click_lb != null ? pct(on.detail_click_lb, 2) + "%" : `— 상세 조회 ${on.views}건`}`, subm: `조회당 추천 클릭(하한) ${on.clicks}건` }) +
    `</div><div class="row c75"><section class="panel">${mhead("구간별 정답도", sm.preliminary ? "예비 — 다시 판정 전" : "")}${bands}</section>
      <section class="panel">${mhead("클릭")}${cst("unknown", "노출 기록 없음")}<p class="body" style="margin-top:12px">비슷한 공고 목록이 화면에 보인 순간이 기록되지 않아 클릭률을 셀 수 없습니다.</p>
      <p class="body muted">지금 셀 수 있는 것: 최근 ${on.days}일 상세 조회 ${fmt(on.views)}건 · 추천 클릭 ${fmt(on.clicks)}건 — 조회 중에 추천이 안 떴던 것까지 분모라 하한입니다.</p>
      <p class="body muted" style="margin-top:12px">다음 할 일: similar_list_shown 이벤트 추가 (개인정보 확인 먼저)</p></section></div>${dis}`, seq);
}

// ── ⑤-1 판정(블라인드 2단계) ─────────────────────────────────────────
const GR = [[3, "지원할 만함"], [2, "비슷함"], [1, "관련만"], [0, "무관"], ["-", "판단 불가"]];
const FL = [["same_posting", "같은 공고"], ["same_company", "같은 회사"], ["dup_in_list", "목록 안 중복"], ["closed_at_judging", "판정 때 마감"], ["posting_quality", "공고 품질"]];
const RS = [["role_differs", "직군이 다름"], ["career_differs", "경력이 다름"], ["company_name_drove", "회사 이름이 점수를 끌어올림"], ["template_text", "템플릿 문구가 비슷함"], ["generic_title", "흔한 제목이라 가까움"], ["stale_vector_no_explain", "벡터가 오래돼 설명 불가"], ["agree_with_model", "모델 점수와 같은 판단"], ["other", "기타 — 메모"]];
function blindCard(lab, j) {
  const lines = String(j.main_tasks || "").split(/\n/).map((x) => x.trim()).filter(Boolean);
  return `<section class="panel"><div class="hint">${esc(lab)}</div><div class="j-t" style="font-size:16px;font-weight:600;margin-top:12px">${esc(j.title)}</div>
    <dl class="kv"><dt>회사</dt><dd>${esc(j.company)}</dd><dt>경력</dt><dd>${esc(j.career || "표기 없음")}</dd><dt>지역</dt><dd>${esc(j.location || "표기 없음")}</dd>
    <dt>기술스택</dt><dd>${esc((j.tech_stack || []).join(", ") || "표기 없음")}</dd></dl>
    <div class="excerpt"><div class="subhead">주요업무</div><p>${esc(lines.slice(0, 6).join("\n") || "본문 없음")}</p>
    <a href="${esc(j.url)}" target="_blank" rel="noopener">${Math.min(lines.length, 6)}줄까지 · 원문 보기 ↗</a></div></section>`;
}
function gradeRow(sel, flags, saveLabel) {
  return `<div class="grades" id="grades">${GR.map(([k, v]) => `<button class="btn ${String(sel) === String(k) ? "sel2" : ""}" data-g="${k}" type="button"><span>${k}</span><span>${v}</span></button>`).join("")}</div>
    <div class="flags"><span class="hint">결함 표시${MOBILE() ? " (점수와 따로)" : ""}</span>${FL.map(([k, v]) => `<label><input type="checkbox" value="${k}" ${flags.includes(k) ? "checked" : ""}>${v}</label>`).join("")}</div>
    <div class="rate-bar" style="margin-top:20px"><span class="saved" id="saveState"></span><button class="btn" id="saveGrade" type="button">${esc(saveLabel)}</button></div>`;
}
function bindGrades(st) {
  document.querySelectorAll("#grades .btn").forEach((b) => b.addEventListener("click", () => {
    st.grade = b.dataset.g;
    document.querySelectorAll("#grades .btn").forEach((x) => x.classList.toggle("sel2", x === b));
  }));
}
async function pageRating(args, seq) {
  if (S.rate && S.rate.step === 2) return rating2(seq);
  const judgeBox = `<input class="judge" id="judgeIn" value="${esc(S.judge)}" placeholder="판정자 이름" maxlength="40" aria-label="판정자">`;
  if (!S.judge) {
    main(phead("정답도", "사람 판정 1단계 — 점수를 보지 않고 판정") + `<div class="panel empty">${mhead("판정자부터 적어 주세요", "같은 쌍을 두 사람이 판정하면 둘 다 남습니다")}
      <div class="rate-bar" style="justify-content:flex-start">${judgeBox}<button class="btn" id="judgeGo" type="button">판정 시작 ›</button></div>
      <p class="muted">처음이면 <a class="linkbtn" href="/guideline" target="_blank">판정 가이드 v0.1 ↗</a> 를 먼저 읽어 주세요(3분).</p></div>`, seq);
    $("judgeGo").addEventListener("click", () => { S.judge = $("judgeIn").value.trim(); if (!S.judge) { $("judgeIn").classList.add("need"); return; } store.set("recsys-judge", S.judge); render(); });
    return;
  }
  const it = await api(`/api/rating/next?judge=${encodeURIComponent(S.judge)}&skip=${encodeURIComponent(S.skip.join(","))}`);
  if (seq !== renderSeq) return;
  if (it.done) {
    main(phead("정답도", "사람 판정") + `<div class="panel empty">${cst("ok", "세트를 다 판정했습니다")}<p>${it.pairs_done} / ${it.pairs_total}쌍. 정답도 탭에서 구간별 값을 봅니다.</p><a class="btn" href="#/accuracy">정답도 보기 ›</a></div>`, seq);
    return;
  }
  const st = { item: it, grade: null };
  S.rate = { step: 1, ...st };
  main(phead("정답도", "사람 판정 1단계 — 점수를 보지 않고 판정") +
    `<section class="panel"><div class="rate-bar"><div class="mhead" style="margin:0"><h3>${it.main ? `출발 공고 ${it.source_index} / ${it.n_sources}` : "보고용 출발 공고"} · 후보 ${it.shown_order} / ${it.n_cands}</h3><span class="hint">후보 순서는 무작위 · 세트 ${esc(it.set_version)} 고정</span></div>
      <div class="progline"><span>${judgeBox}</span><span>${it.pairs_done} / ${it.pairs_total}쌍</span><span class="lp-bar"><i style="width:${(it.pairs_done / it.pairs_total) * 100}%"></i></span></div></div></section>
    <div class="row c66">${blindCard("A 출발 공고", it.a)}${blindCard("B 후보", it.b)}</div>
    <section class="panel">${mhead("판정", "키 3 · 2 · 1 · 0 · - · 점수·순위는 저장 뒤에 보입니다")}${gradeRow(null, [], "저장하고 2단계 보기 ›")}</section>`, seq);
  bindGrades(S.rate);
  $("judgeIn").addEventListener("change", (e) => { S.judge = e.target.value.trim(); store.set("recsys-judge", S.judge); });
  $("saveGrade").addEventListener("click", () => saveGrade("first"));
}
async function saveGrade(pass) {
  const st = S.rate, it = st.item, ss = $("saveState");
  if (st.grade == null) { ss.textContent = "■ 점수를 먼저 고르세요"; return; }
  const flags = [...document.querySelectorAll(".flags input:checked")].map((x) => x.value);
  ss.textContent = "저장 중…";
  $("saveGrade").disabled = true;
  try {
    const body = { task: "pair", source_job: it.source_job, cand_job: it.cand_job, judge: S.judge, pass, flags, set_version: it.set_version, shown_order: it.shown_order };
    if (st.grade === "-") { body.cannot_judge = true; } else body.grade = +st.grade;
    const r = await post("/api/label", body);
    S.rate = { ...st, step: 2, saved: r, flags, revising: false };
    ss.textContent = `저장됨 ${hm(r.judged_at)}`;
    rating2(renderSeq);
  } catch (e) { ss.textContent = `■ ${e.message}`; $("saveGrade").disabled = false; }
}
async function rating2(seq) {
  const st = S.rate, it = st.item, r = st.saved;
  let d;
  try { d = await api(`/api/explain?a=${it.source_job}&b=${it.cand_job}`); } catch (e) { d = null; }
  if (seq !== renderSeq) return;
  S.why = d;
  const gname = r.cannot_judge ? "판단 불가" : `${r.grade} ${GR.find((g) => String(g[0]) === String(r.grade))[1]}`;
  const fl = (r.flags || []).map((f) => (FL.find((x) => x[0] === f) || [f, f])[1]);
  const s = S.sum;
  main(phead("정답도", "사람 판정 2단계 — 왜 이 점수?") +
    `<section class="panel" style="padding:12px 24px"><div class="rate-bar"><div class="mhead" style="margin:0"><h3>내 판정 ${esc(gname)}${fl.length ? ` · ${esc(fl.join(", "))} 표시` : ""}</h3><span class="hint">저장됨 ${hm(r.judged_at)} · 고치면 기록에 남음</span></div><button class="btn" id="revise" type="button">판정 고치기</button></div><div id="reviseBox"></div></section>` +
    (d ? `${whyLayout(d, s).banners}<div class="row c66 ab-strip">${jobCard("A", d.a, d)}${jobCard("B", d.b, d)}</div>${pairKpis(d)}
    <div class="row c75"><section class="panel" id="ablBody"></section><section class="panel">${mhead("이유 하나", "내 판정과 점수가 왜 같거나 다른가")}
      <div class="radios">${RS.map(([k, v]) => `<label><input type="radio" name="rs" value="${k}">${v}</label>`).join("")}</div>
      <input class="field" id="rsNote" placeholder="메모 (기타일 때)" maxlength="300" style="margin-top:12px">
      <div class="rate-bar" style="margin-top:12px"><span class="saved" id="rsState"></span><button class="btn" id="rsSave" type="button" style="width:100%;justify-content:flex-start;height:44px">이유 저장하고 다음 후보 ›</button></div></section></div>
    <div class="row c75"><section class="panel">${checklistHTML(d)}</section><section class="panel">${rulesHTML(d, s)}</section></div>
    ${fold("모델이 본 글", `A ${fmt(d.text.a.chars)}자 · B ${fmt(d.text.b.chars)}자`, textHTML(d))}` : `<div class="panel">${cst("unknown", "풀이를 불러오지 못함")}</div>`), seq);
  paintAbl();
  checkOllama();
  $("revise").addEventListener("click", () => {
    const box = $("reviseBox");
    box.innerHTML = `<div style="margin-top:16px">${gradeRow(r.cannot_judge ? "-" : r.grade, r.flags || [], "고친 판정 저장")}</div>`;
    S.rate.grade = r.cannot_judge ? "-" : String(r.grade);
    bindGrades(S.rate);
    $("saveGrade").addEventListener("click", () => saveGrade("revise"));
  });
  $("rsSave")?.addEventListener("click", async () => {
    const code = document.querySelector('input[name="rs"]:checked')?.value;
    const ss = $("rsState");
    if (!code) { ss.textContent = "■ 이유를 하나 고르세요"; return; }
    ss.textContent = "저장 중…";
    try {
      const x = await post("/api/label", { task: "pair", kind: "reason", source_job: it.source_job, cand_job: it.cand_job, judge: S.judge, reason_code: code, note: $("rsNote").value, set_version: it.set_version });
      ss.textContent = `저장됨 ${hm(x.judged_at)}`;
      S.rate = null;
      window.scrollTo(0, 0);
      render();
    } catch (e) { ss.textContent = `■ ${e.message}`; }
  });
}
document.addEventListener("keydown", (e) => {
  if (S.route.page !== "rating" || !S.rate || /INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName || "")) return;
  if (S.rate.step === 2 && !$("reviseBox")?.innerHTML) return;
  const b = document.querySelector(`#grades .btn[data-g="${e.key}"]`);
  if (b) { b.click(); e.preventDefault(); }
  if (e.key === "Enter" && $("saveGrade")) $("saveGrade").click();
});

// ── ⑥ 회차 비교 ─────────────────────────────────────────────────────
const MET = [["shown_fill", "추천 5개를 채운 출발 공고(화면)", (v) => pct(v) + "%"], ["stored_fill", "추천 5개를 채운 출발 공고(저장)", (v) => pct(v) + "%"],
  ["top1_p50", "1위 점수 중앙값", (v) => v.toFixed(3)], ["max_hits", "한 공고 최대 횟수", (v) => fmt(v) + "회"], ["gini", "지니(0회 포함)", (v) => v.toFixed(3)],
  ["coverage", "카탈로그 커버리지", (v) => pct(v) + "%"], ["det_same_name_companies", "감지기 회사 쌍", (v) => fmt(v)], ["det_job_dup_pairs", "사본 공고 추천", (v) => fmt(v)]];
function spark(vals) {
  if (vals.length < 2) return "";
  const mn = Math.min(...vals), mx = Math.max(...vals), w = 120, h = 28;
  const pts = vals.map((v, i) => `${(i / (vals.length - 1)) * w},${h - 3 - ((v - mn) / (mx - mn || 1)) * (h - 6)}`);
  return `<svg class="spark" viewBox="0 0 ${w} ${h}"><path d="M${pts.join("L")}"/></svg>`;
}
async function pageCycles(args, seq) {
  const s = S.sum || (await loadSummary());
  const H = await api("/api/history");
  const cur = s;
  const like = H.items.filter((r) => r.trigger === "auto" && r.config_hash === cur.config_hash && r.recipe_hash === cur.recipe_hash);
  const prev = H.prev;
  const curVals = { shown_fill: cur.coverage.shown_fill, stored_fill: cur.coverage.stored_fill, top1_p50: cur.scores.top1_p50, max_hits: cur.concentration.max_hits,
    gini: cur.concentration.gini, coverage: cur.concentration.coverage, det_same_name_companies: cur.rules.detectors.same_name_companies, det_job_dup_pairs: cur.rules.detectors.job_dup_pairs };
  const trend = like.length >= 2
    ? `<table class="tbl fit"><tbody>${MET.map(([k, lab, f]) => { const v = like.map((r) => r[k]).filter((x) => x != null); return `<tr><td>${lab}</td><td>${spark(v)}</td><td class="n">${v.length ? f(v[v.length - 1]) : "없음"}</td></tr>`; }).join("")}</tbody></table><p class="hint" style="margin-top:8px">같은 설정의 auto 기록 ${like.length}개</p>`
    : `${cst("unknown", "지난 회차 없음")}<p class="body" style="margin-top:12px">같은 설정의 회차 기록이 ${like.length}개라 추이를 그릴 수 없습니다. 2회차부터 선이 생깁니다.</p>
       <p class="body muted">다음 자동 기록: 크롤이 끝나고 유사도 계산 바로 뒤 · 지금까지 기록 ${H.items.length}줄(설정 해시 없는 옛 줄 ${H.items.filter((r) => r.trigger === "legacy").length})</p>
       <button class="btn" type="button" data-act="record" style="margin-top:20px">이번 회차 기록</button>`;
  const why = H.compare === "같은 설정" ? "" : H.compare;
  const rows = MET.map(([k, lab, f]) => {
    const c = curVals[k], p = prev ? prev[k] : null;
    const dv = c != null && p != null ? c - p : null;
    return `<tr><td>${lab}</td><td class="n">${c != null ? f(c) : "계산 전"}</td><td class="n">${p != null ? f(p) : "없음"}</td><td class="n">${dv != null ? (k.includes("fill") || k === "coverage" ? `${dv >= 0 ? "+" : "−"}${Math.abs(dv * 100).toFixed(1)}%p` : sgn(dv)) : esc(why === "설정 바뀜" ? "설정 바뀜" : "2회차부터")}</td></tr>`;
  }).join("");
  const all = H.items.slice().reverse().map((r) => `<tr><td class="nowrap">${esc(mdhm(r.at))}</td><td class="nowrap">${esc(r.cycle_id ? mdhm(r.cycle_id) : "기록 없음")}</td><td>${esc({ auto: "자동", manual: "손으로", legacy: "옛 형식" }[r.trigger] || r.trigger)}</td>
    <td class="n">${r.shown_fill != null ? pct(r.shown_fill) + "%" : r.full_rate != null ? pct(r.full_rate) + "%*" : "없음"}</td><td class="n">${r.top1_p50 != null ? r.top1_p50.toFixed(3) : "없음"}</td><td class="n">${fmt(r.max_hits)}</td>
    <td class="n">${r.gini != null ? r.gini.toFixed(3) + (r.trigger === "legacy" ? "*" : "") : "없음"}</td><td class="n">${fmt(r.det_same_name_pairs ?? r.v_same_name)}</td></tr>`).join("");
  main(phead("회차 비교", "이번 회차와 지난 자동 회차를 같은 설정끼리 비교합니다") +
    `<div class="row c75"><section class="panel">${mhead("지표 추이")}${trend}</section>
      <section class="panel">${mhead("추천 목록이 바뀐 정도")}${cst("unknown", "이전 목록 없음")}<p class="body" style="margin-top:12px">계산 전에 지난 목록을 지우기 때문에 비교할 수 없습니다.</p>
      <p class="body muted" style="margin-top:12px">다음 할 일: 계산 전에 job_similar_prev 로 복사 (데이터 담당)</p></section></div>
    <div class="row c75"><section class="panel">${mhead("이번 회차 값", prev ? `지난 = ${esc(mdhm(prev.at))} 자동 기록` : "비교할 지난 값이 생기면 오른쪽에 Δ가 붙습니다")}
      <table class="tbl fit"><thead><tr><th>지표</th><th class="n">이번</th><th class="n">지난</th><th class="n">Δ</th></tr></thead><tbody>${rows}</tbody></table></section>
      <section class="panel">${mhead("기록 줄", "history.jsonl · * = 옛 형식(지니 0회 제외)")}<div class="tablewrap"><table class="tbl"><thead><tr><th>기록</th><th>회차</th><th>계기</th><th class="n">채움</th><th class="n">1위</th><th class="n">최대</th><th class="n">지니</th><th class="n">감지</th></tr></thead><tbody>${all || `<tr><td colspan="8" class="muted">기록 없음</td></tr>`}</tbody></table></div></section></div>`, seq);
}

// ── ⑦ 설정 ──────────────────────────────────────────────────────────
async function pageSettings(args, seq) {
  const s = S.sum || (await loadSummary());
  const c = s.config;
  let st = null;
  try { st = await api("/api/set"); } catch (_) {}
  const kv = (rows) => `<table class="tbl fit"><tbody>${rows.map((r) => `<tr><td>${esc(r[0])}<small>${esc(r[2] || "")}</small></td><td class="n">${esc(r[1])}</td></tr>`).join("")}</tbody></table>`;
  main(phead("설정", "store/vectors/config.py · 환경변수 SEMANTIC_* · 읽기 전용") +
    `<div class="row c66"><section class="panel">${mhead("추천기 설정", `설정 해시 ${esc(s.config_hash)}`)}${kv([["임베딩 모델", c.model], ["추천 개수 TOP_K", c.top_k], ["점수 하한", c.min_score, "이 아래는 비슷하다고 부르지 않음"], ["중복 점수", c.dup_score, "이 위는 사실상 같은 공고"], ["회사(계열) 상한", c.max_per_company], ["후보 수", c.candidates, "HNSW 이웃"], ["ef_search", c.ef_search], ["계열 묶음", c.company_groups + "개"], ["임베딩 글 레시피", s.recipe_hash, "text.py + 2,000자 상한의 해시"]])}</section>
      <section class="panel">${mhead("상태 문턱", "제안 — 자동 10회차 뒤 다시 정함 · Search·Ranking 확인 전")}${kv([["빨강 · 화면 채움", "95% 미만"], ["빨강 · 임베딩 대기", "모집중의 5% 넘음"], ["빨강 · 유사도 계산 나이", "6시간 넘음"], ["빨강 · 불변 규칙", "0 넘음"], ["빨강 · 감지기 회사 쌍", "0 넘음(회사 합치기 전까지)"], ["주황 · 마감된 대상", "2% 넘음(1시간 뒤)"], ["주황 · 채움 Δ", "−1%p 넘게"], ["주황 · 지니 Δ", "+0.03 넘게"], ["주황 · 최대 횟수 Δ", "+50% 넘게"], ["주황 · 커버리지 Δ", "−3%p 넘게"]])}</section></div>
    <div class="row c66"><section class="panel">${mhead("판정 세트", st ? `${esc(st.set_version)} · ${esc(mdhm(st.created_at))} 고정` : "")}${st ? kv([["seed", st.seed], ["본 세트", st.n_main + "개", "1위 점수 구간별 10개"], ["보고용", st.n_report + "개", "감지기에 걸린 출발 공고"], ["보류(held out)", st.n_held_out + "개", "본 세트의 1/3"], ["구간 가중", Object.entries(st.band_weights).map(([k, v]) => `${k} ${pct(v, 0)}%`).join(" · ")], ["판정 가이드", "v0.1"]]) : `<p class="muted">세트를 불러오지 못함</p>`}
      <a class="btn" style="margin-top:16px" href="/guideline" target="_blank">판정 가이드 v0.1 ↗</a></section>
      <section class="panel">${mhead("이 콘솔", "127.0.0.1 전용 — 판정을 쓰는 곳이라 터널로 공개하지 않음")}${kv([["스냅샷 걸린 시간", s.took_s + "초"], ["요약 캐시", s.server ? `${s.server.cache_s}초 (지금 ${s.server.cache_age_s}초 지남)` : "60초"], ["기록 파일", "var/recsys/history.jsonl"], ["판정 파일", "var/recsys/labels.jsonl (덧붙이기만)"]])}</section></div>`, seq);
}

const PAGES = { overview: pageOverview, why: pageWhy, rules: pageRules, concentration: pageConc, accuracy: pageAcc, rating: pageRating, cycles: pageCycles, settings: pageSettings };

// ── 진행 중인 작업 ─────────────────────────────────────────────────
function jobSteps(j) {
  return `<ol class="steps">${j.steps.map((st) => `<li class="${st.status}"><span class="s-n">${esc(st.label)}</span><span class="s-t">${st.status === "running" ? "진행 중" : st.status === "queued" ? "대기" : st.status === "skipped" ? "건너뜀" : st.elapsed != null ? st.elapsed + "초" : ""}</span>
    ${st.note || (st.result && st.result.delta != null) ? `<span class="s-r">${esc(st.result && st.result.delta != null ? `→ ${st.result.score.toFixed(3)} · ${sgn(st.result.delta)}` : st.note)}${st.next ? ` → ${esc(st.next)}` : ""}</span>` : ""}</li>`).join("")}</ol>`;
}
const JST = { running: "진행 중", done: "끝", failed: "실패", cancelled: "멈춤" };
function paintJobs() {
  const run = S.jobs.filter((j) => j.state === "running");
  const pill = $("jobsPill");
  if (!S.jobs.length) { pill.classList.add("hide"); }
  else {
    pill.classList.remove("hide");
    pill.innerHTML = run.length ? `<span class="dot run"></span>작업 진행 중 ${run.length} · ${run[0].finished}/${run[0].n}` : `<span class="dot"></span>최근 작업 ${S.jobs.length}`;
  }
  const fresh = run.find((j) => j.kind === "snapshot");
  $("btnFresh").disabled = !!fresh; $("btnRecord").disabled = !!fresh;
  $("btnFresh").textContent = fresh && !fresh.meta.record ? `재는 중 ${fresh.finished}/${fresh.n}` : "지금 다시 재기";
  $("btnRecord").textContent = fresh && fresh.meta.record ? `기록 중 ${fresh.finished}/${fresh.n}` : "이번 회차 기록";
  if (!S.panelOpen) return;
  const p = $("jobsPanel");
  p.innerHTML = `<h3>진행 중인 작업 <button class="iconbtn" id="jobsClose" type="button" aria-label="닫기" style="width:32px;height:32px">✕</button></h3>` +
    (S.jobs.length ? S.jobs.slice(0, 8).map((j) => `<div class="job"><div class="job-h"><b>${esc(j.title)}</b>${j.state === "running" ? `<button class="btn sm" data-cancel="${esc(j.id)}" type="button">멈추기</button>` : cst(j.state === "done" ? "ok" : j.state === "cancelled" ? "unknown" : "bad", JST[j.state])}</div>
      <div class="job-m">${esc(j.created)} 시작 · ${j.finished}/${j.n} 단계 · ${j.elapsed}초${j.eta_s != null ? ` · 남은 시간 약 ${Math.ceil(j.eta_s)}초` : ""}${j.kind === "ablation" ? ` · <a class="linkbtn" href="#/why/${esc(j.meta.a)}/${esc(j.meta.b)}">쌍 보기 ›</a>` : ""}</div>${jobSteps(j)}</div>`).join("")
      : `<p class="body muted">아직 누른 작업이 없습니다. '지금 다시 재기'·'이번 회차 기록'·'다시 계산해서 보기'가 여기에 단계별로 보입니다.</p>`);
  $("jobsClose").onclick = () => openPanel(false);
  p.querySelectorAll("[data-cancel]").forEach((b) => (b.onclick = () => post(`/api/jobs/${b.dataset.cancel}/cancel`).then(() => pollJobs(true))));
}
function openPanel(on) {
  S.panelOpen = on;
  $("jobsPanel").classList.toggle("hide", !on);
  paintJobs();
}
let pollT = null, prevStates = {};
async function pollJobs(now) {
  clearTimeout(pollT);
  try {
    const d = await api("/api/jobs");
    S.jobs = d.items;
    if (S.offline) { await loadSummary(); }
  } catch (_) {
    S.offline = true; paintShell();
  }
  for (const j of S.jobs) {
    const was = prevStates[j.id];
    if (was === "running" && j.state !== "running" && j.kind === "snapshot") {
      await loadSummary();
      if (!["rating"].includes(S.route.page)) render();
    }
    prevStates[j.id] = j.state;
    if (j.kind === "ablation" && S.why && j.meta.a === S.why.a.key && j.meta.b === S.why.b.key) {
      S.ablJob = j;
      if (j.state === "done" && j.result && j.result.state === "done") S.why.cached = null;
    }
  }
  paintJobs();
  if (S.why && $("ablBody")) paintAbl();
  const running = S.jobs.some((j) => j.state === "running");
  pollT = setTimeout(pollJobs, running ? 600 : 8000);
}

// ── 이벤트 묶기 ─────────────────────────────────────────────────────
async function startSnap(record) {
  try {
    await post(record ? "/api/record" : "/api/refresh");
    openPanel(true);
    pollJobs(true);
  } catch (e) { alert(e.message); }
}
$("btnFresh").addEventListener("click", () => startSnap(false));
$("btnRecord").addEventListener("click", () => startSnap(true));
$("jobsPill").addEventListener("click", () => openPanel(!S.panelOpen));
$("cycleSel").addEventListener("change", (e) => { if (e.target.value) { location.hash = "#/cycles"; e.target.value = ""; } });
document.addEventListener("click", (e) => {
  const tr = e.target.closest("tr[data-href]");
  if (tr && !e.target.closest("a,button")) location.hash = tr.dataset.href;
  if (e.target.closest("#ablRun")) runAbl();
  if (e.target.closest("#ablCancel") && S.ablJob) post(`/api/jobs/${S.ablJob.id}/cancel`).then(() => pollJobs(true));
  if (e.target.closest("[data-act=record]")) startSnap(true);
});
// 좁은 화면 가로 탭의 양끝 화살표 — 넘칠 때만, 낱말이 잘려 보이지 않게 끝을 흐린다
function updateArrows() {
  const t = $("tabs"), l = document.querySelector(".tabarr.l"), r = document.querySelector(".tabarr.r");
  const over = MOBILE() && t.scrollWidth > t.clientWidth + 2;
  l.classList.toggle("on", over && t.scrollLeft > 4);
  r.classList.toggle("on", over && t.scrollLeft + t.clientWidth < t.scrollWidth - 4);
}
$("tabs").addEventListener("scroll", updateArrows, { passive: true });
document.querySelector(".tabarr.l").addEventListener("click", () => $("tabs").scrollBy({ left: -160, behavior: "smooth" }));
document.querySelector(".tabarr.r").addEventListener("click", () => $("tabs").scrollBy({ left: 160, behavior: "smooth" }));
let wasMobile = MOBILE();
window.addEventListener("resize", () => {
  updateArrows();
  if (MOBILE() !== wasMobile) { wasMobile = MOBILE(); render(); }
});
window.addEventListener("hashchange", () => { if (S.route.page === "rating" && parseHash().page !== "rating") S.rate = null; render(); });

(async function boot() {
  await loadSummary();
  render();
  pollJobs();
  setInterval(async () => { const was = S.offline; await loadSummary(); if (was !== S.offline && S.route.page === "overview") render(); }, 60000);
})();
