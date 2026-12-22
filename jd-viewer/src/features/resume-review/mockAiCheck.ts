/**
 * 개발 전용 — AI 글 검사의 지어낸 답(mock.ts 가 DEV 에서만 읽는다). 서버 `aicheck.py` 의 규칙 몇 개만 흉내 낸다.
 * 화면을 보려는 것이지 같은 판단을 내려는 것이 아니다 — 진짜 규칙과 문턱은 서버에만 있다.
 */
import type { AiCheck, AiFinding, AiSignal } from './api'
import { SECTION_KEYS, type SectionKey, type Sections } from './utils/sections'

const RULES: [string, RegExp, string, string, string][] = [
  ['opener', /^(?:안녕하세요|저는\s.{0,40}(?:개발자|엔지니어)입니다)/, '틀에 박힌 첫 문장', "'저는 ~하는 개발자입니다' 같은 첫 문장은 AI 자기소개에 아주 흔해요.", '가장 자신 있는 일 하나로 바로 시작해 보세요.'],
  ['comma_connective', /^(?:또한|특히|아울러|나아가|이를\s?통해|따라서),/, 'AI 상투어', "문장 첫머리 접속어 뒤 쉼표('또한,' '특히,')는 AI 글에서 훨씬 자주 보여요.", '접속어를 빼고 바로 내용으로 시작해 보세요.'],
  ['lesson', /밑거름이\s?되|계기가\s?되었|교훈을\s?얻/, 'AI 상투어', "'밑거름·계기·교훈을 얻었다' 같은 마무리 문장은 AI 글의 전형이에요.", '배운 것을 다음에 실제로 어떻게 썼는지로 바꿔 보세요.'],
  ['cliche', /누구보다|열정(?:을|으로|적)|최선을\s?다하|책임감\s?있게/, 'AI 상투어', '누구나 쓰는 다짐 문장이라 읽는 사람이 건너뛰어요.', '그 성향을 보여 준 사례 하나로 바꿔 보세요.'],
  ['closer', /(?:성장하는|기여하는)\s?(?:개발자|인재)가\s?되(?:겠|고자)/, '틀에 박힌 끝 문장', "'~하는 개발자가 되겠습니다' 같은 다짐 마무리는 AI 글의 전형이에요.", '다짐 대신 다음에 할 일이나 실제 결과로 끝내 보세요.'],
  ['clause_comma', /[가-힣](?:며|고|하여|면서),/, '연결 어미 뒤 쉼표', "'~하며,' '~하고,'처럼 연결 어미 뒤에 쉼표를 찍는 것은 AI 글에서 사람 글보다 약 다섯 배 많아요(KatFishNet).", '쉼표를 빼거나 두 문장으로 나눠 보세요.'],
]

function spans(text: string): [number, number][] {
  const out: [number, number][] = []
  let pos = 0
  for (const line of text.split('\n')) {
    const cuts = [0, ...[...line.matchAll(/[.!?](?=\s|$)/g)].map((m) => (m.index ?? 0) + 1), line.length]
    for (let i = 0; i + 1 < cuts.length; i++) {
      let s = pos + cuts[i]
      let e = pos + cuts[i + 1]
      while (s < e && /[\s\-·•*]/.test(text[s])) s++
      while (e > s && /\s/.test(text[e - 1])) e--
      if (e > s) out.push([s, e])
    }
    pos += line.length + 1
  }
  return out
}

export function mockAiCheck(sections: Sections, versionSeq: number | null = null): AiCheck {
  const findings: AiFinding[] = []
  const sents: string[] = []
  for (const k of SECTION_KEYS.filter((x): x is SectionKey => x === 'intro' || x === 'career' || x === 'project')) {
    const text = sections[k] ?? ''
    for (const [s, e] of spans(text)) {
      const sent = text.slice(s, e)
      if (sent.length >= 12) sents.push(sent)
      const hits = RULES.filter(([, rx]) => rx.test(sent))
      if (!hits.length) continue
      const [rule, rx, label, reason, hint] = hits[0]
      findings.push({ section: k, span_start: s, span_end: e, quote: sent, rule, cues: hits.map((h) => h[0]), label, matched: sent.match(rx)?.[0] ?? '', reason, hint })
    }
  }
  const n = sents.length
  const enough = n >= 8
  const pct = (f: (s: string) => boolean) => (n ? Math.round((1000 * sents.filter(f).length) / n) / 10 : 0)
  const sig = (id: string, label: string, value: number, threshold: number, human: number | null, ai: number | null, source: string, direction: 'ge' | 'le' = 'ge'): AiSignal => ({
    id,
    label,
    unit: id === 'sentence_len_cv' ? 'ratio' : 'pct',
    value: enough ? value : null,
    threshold,
    direction,
    used: true,
    hit: enough && (direction === 'ge' ? value >= threshold : value <= threshold),
    ref: { human, ai, source },
  })
  const lens = sents.map((s) => s.length)
  const mean = lens.reduce((a, b) => a + b, 0) / Math.max(1, n)
  const cv = mean ? Math.sqrt(lens.reduce((a, b) => a + (b - mean) ** 2, 0) / Math.max(1, n)) / mean : 0
  const signals = [
    sig('comma_sentence_pct', '쉼표가 든 문장', pct((s) => s.replace(/\([^()]*\)/g, '').includes(',')), 43.67, 26.31, 61.03, 'KatFishNet Table 2 (에세이)'),
    sig('clause_comma_pct', '연결 어미(~며, ~고) 뒤 쉼표', pct((s) => RULES[5][1].test(s)), 11.97, 4.1, 19.83, 'KatFishNet App. G (쉼표 가운데)'),
    sig('connective_comma_pct', "문장 첫 접속어 뒤 쉼표('또한,')", pct((s) => RULES[1][1].test(s)), 10, null, null, 'LREAD §5.2 (수치 없음, 문턱은 자체 가정)'),
    sig('nominal_stack_pct', '추상 명사(~성·~화·~력)가 몰린 문장', 0, 15, null, null, 'LREAD §5.2 (수치 없음, 문턱은 자체 가정)'),
    sig('phrase_pct', 'AI 상투어가 든 문장', pct((s) => RULES.slice(2, 5).some(([, rx]) => rx.test(s))), 20, null, null, '자체 규칙(T0-AITONE-01), 문턱은 자체 가정'),
    sig('sentence_len_cv', '문장 길이 고르기(변동계수)', Math.round(cv * 1000) / 1000, 0.25, null, null, 'burstiness (자체 가정)', 'le'),
  ]
  const nHits = signals.filter((s) => s.hit).length
  return {
    enough,
    n_sentences: n,
    min_sentences: 8,
    level: enough ? (nHits >= 3 ? 'high' : nHits >= 2 ? 'mid' : 'low') : null,
    n_hits: nHits,
    signals,
    findings,
    calibration: { source: 'paper', date: null, n_docs: null },
    note: '참고 지표예요 · 판정이 아니에요. 사람도 이렇게 쓰고, AI 로 쓴 글도 고치면 안 걸려요.',
    sources: ['KatFishNet (ACL 2025, arXiv 2503.00032) — 한국어 LLM 글의 쉼표 사용', 'LREAD (arXiv 2601.19913) — 사람 판정자가 쓰는 단서(문장 첫 접속어 뒤 쉼표 등)'],
    version_seq: versionSeq,
  }
}
