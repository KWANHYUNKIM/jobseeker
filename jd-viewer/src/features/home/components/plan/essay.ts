/**
 * 공고 본문에서 자기소개서 문항을 줍는다 — 사이트에 따로 된 칸이 없어 '전형 절차' 근처의 문장으로 찾는다.
 * 문항으로 보는 줄: 자소서 낱말(지원 동기·입사 후 포부·성장 과정·자기소개…)이나 글자 수('700자')가 있고,
 * 묻는 꼴(~주세요·~하십시오·~기술·~서술·~작성·?)로 끝나는 짧은 줄. 같은 문항은 한 번, 최대 MAX 개.
 */
const TOPIC = /자기\s*소개|지원\s*동기|입사\s*후|포부|성장\s*(과정|배경)|가치관|강점|약점|장단점|협업|갈등|실패|도전|경험/
const LIMIT = /\d{2,4}\s*자(\s*(이내|내외|이하))?/
const ASK = /(주세요|주십시오|하십시오|하시오|바랍니다|기술|서술|작성|적어|쓰시오|\?|？)\s*[)\]）】.]*\s*$/
const LEAD = /^\s*(?:[-*•·▶▷■□○●◦]|\d{1,2}\s*[.)]|[①-⑩]|Q\d*\s*[.:)]?|문항\s*\d*\s*[.:)]?)\s*/
const MAX = 5

export function essayQuestions(text: string | null | undefined): string[] {
  const out: string[] = []
  for (const raw of (text ?? '').split(/\r?\n/)) {
    const line = raw.replace(LEAD, '').trim()
    if (line.length < 8 || line.length > 220) continue
    const limit = LIMIT.test(line)
    if (!(TOPIC.test(line) && (ASK.test(line) || limit)) && !(limit && ASK.test(line))) continue
    if (/전형|절차|우대|자격|근무|급여|복리/.test(line) && !limit) continue
    if (!out.includes(line)) out.push(line)
    if (out.length >= MAX) break
  }
  return out
}
