export type LetterJob = { id: string; company: string; title: string; deadline: string; hints: string[] }
export type LetterCatalog = { date: string; jobs: LetterJob[] }
export const prompts = [
  ['지원동기', '이 회사에서 꼭 풀고 싶은 문제는 무엇인가요?', '공고에서 눈에 띈 업무 하나와 그 일에 관심을 갖게 된 경험을 연결하세요.'],
  ['직무 역량', '지원 직무와 가장 가까운 경험은 무엇인가요?', '팀이 만든 것과 내가 직접 맡은 부분을 나누고, 기술을 선택한 근거를 적어 보세요.'],
  ['문제 해결', '어떤 문제를 발견했고, 해결됐다는 걸 어떻게 확인했나요?', '원인 확인 → 다른 방법과 비교 → 직접 바꾼 부분 → 검증 결과 순서로 적어 보세요.'],
  ['협업 경험', '팀에서 의견이 달랐을 때 어떻게 합의를 이끌었나요?', '상대의 우려와 내가 제안한 판단 기준, 결정 이후 달라진 점을 적어 보세요.'],
  ['입사 후 기여', '입사 후 어떤 업무에서 먼저 기여할 수 있나요?', '경험한 문제와 회사의 실제 업무를 연결하고 첫 단계에서 확인할 것을 정하세요.'],
] as const

export const sources = [
  ['영상 · 2026', '널널한 개발자 TV · 개발자 지원 서류', '이력서, 자기소개서와 포트폴리오를 함께 다룬 공개 영상입니다.', 'https://www.youtube.com/watch?v=GKsxRVfNw3U'],
  ['영상 · 2026', '개발자 취업 알려주는 채드 · 이력서 첫인상', '면접관이 처음 살펴보는 부분과 프로젝트 경험을 정리하는 방법을 소개합니다.', 'https://www.youtube.com/watch?v=00SJdfQuvaU'],
  ['채용 안내', '토스 · 채용 FAQ', '직무별 공고에서 권하는 서류 작성 방식과 제출 조건을 먼저 확인하세요.', 'https://toss.im/career/faq'],
  ['첨삭 전후', '우아한형제들 · 신입 개발자 이력서 작성기', '기능 목록을 개인의 역할과 책임이 드러나는 경험으로 바꾼 사례입니다.', 'https://techblog.woowahan.com/11998/'],
  ['개발 문화', '카카오 · 2023 신입 개발자 채용', '기술 공유와 동료 간 문제 해결을 소개한 글입니다. 현재 공고와 구분해 읽으세요.', 'https://tech.kakao.com/posts/533'],
  ['공개 합격 사례', '서울신문 · AI 서비스 개발자', '2026 상반기 · 경험을 통해 보유 역량을 보여 주는 유형', 'https://linkareer.com/cover-letter/36701'],
  ['공개 합격 사례', 'GS ITM · RAP 개발자', '2025 하반기 · 지원 이유와 입사 후 성장 계획을 연결하는 유형', 'https://linkareer.com/cover-letter/36268'],
  ['공개 합격 사례', '스핀 · 백엔드 개발자', '2025 하반기 · 자유 형식에서 스스로 성장 방향을 정한 사례', 'https://linkareer.com/cover-letter/35819'],
  ['공개 합격 사례', '엔테크서비스 · 풀스택 웹개발자', '2025 상반기 · 성격과 취미를 포함한 소개, 프로젝트 근거 링크', 'https://linkareer.com/cover-letter/34713'],
  ['공개 합격 사례', '파두 · SSD 펌웨어 개발자', '2023 하반기 · 특정 기술에 관심을 갖게 된 계기로 시작하는 유형', 'https://linkareer.com/cover-letter/33585'],
  ['공개 합격 사례', 'KINX · 프론트엔드 개발자', '2023 하반기 · 자신을 표현하는 단어를 경험으로 설명하는 유형', 'https://linkareer.com/cover-letter/33249'],
  ['공개 합격 사례', '카카오엔터프라이즈 · 백엔드 개발자', '2022 상반기 · 자유 형식에서 프로젝트 운영 경험을 다룬 사례', 'https://linkareer.com/cover-letter/33159'],
] as const

export type Answer = { question: string; body: string; limit: string }
export type Letter = { name: string; answers: Answer[] }
export function blankLetter(name = ''): Letter {
  return { name, answers: prompts.map(([, question]) => ({ question, body: '', limit: '' })) }
}

export function readLetter(raw: string): Letter {
  const value = JSON.parse(raw)
  if (typeof value?.name !== 'string' || !Array.isArray(value.answers) || value.answers.length !== prompts.length ||
    !value.answers.every((a: Answer) => typeof a?.body === 'string' && typeof a.question === 'string' &&
      typeof a.limit === 'string' && /^\d{0,5}$/.test(a.limit))) throw new Error('invalid letter')
  return { name: value.name, answers: value.answers.map(({ question, body, limit }: Answer) => ({ question, body, limit })) }
}

export function letterText(letter: Letter) {
  return [letter.name, ...letter.answers.map(a => a.body.trim() ? [a.question, a.body.trim()].filter(Boolean).join('\n') : '')]
    .filter(Boolean).join('\n\n')
}

export function findJobs(jobs: LetterJob[], query: string) {
  const words = query.trim().toLowerCase().split(/\s+/)
  return jobs.filter(j => words.every(word => (j.company + ' ' + j.title).toLowerCase().includes(word)))
}
