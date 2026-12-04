import type { AlbaPost } from '../../alba/utils/alba'
import type { Application, MyPage } from '../api'
import { isDone } from './my'
import { daysBetween, fmtDay, lastChange } from './myFormat'

/**
 * '연락이 없을 때' 점검 — 진행 중인데 소식이 없는 지원에 이유 후보와 할 일 하나씩을 붙인다.
 * 근거는 우리가 이미 가진 것만: 크롤한 알바 공고(올라온 날·마감·급여·지역)와 내 지원 기록(이력서별 결과).
 * 다른 사이트에 로그인해서 읽지 않는다. 판단은 '가능성'이지 확정이 아니다 — 문구도 그렇게 쓴다.
 */

/** 알바는 보통 며칠 안에 사람을 구한다 — 이 날수 넘게 늦게 내면 '늦게 지원' 후보. */
export const LATE_DAYS = 3
/** 지원하고 이만큼 지나도 소식이 없으면 점검을 보여 준다(알바는 빨리 결정된다 — 채용은 14일 '변화 없음'과 별개). */
export const CHECK_AFTER = { alba: 3, other: 7 } as const
/** 이 지역 같은 단위 급여 중간값보다 이만큼 높으면 '지원자가 몰렸을 수 있다'. */
export const PAY_HIGH = 1.2

export type Action = 'close' | 'alerts' | 'follow_up' | 'switch_resume' | 'profile'
export type Reason = { key: string; title: string; detail: string; action: Action; actionLabel: string }

export function needsCheck(a: Application, now: Date = new Date()): boolean {
  if (isDone(a) || a.stage !== 'applied') return false
  return daysBetween(lastChange(a).on, now) >= (a.ref_kind === 'alba' ? CHECK_AFTER.alba : CHECK_AFTER.other)
}

function median(xs: number[]): number | null {
  if (!xs.length) return null
  const s = [...xs].sort((x, y) => x - y)
  const m = s.length >> 1
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2
}

/** 같은 시·도, 같은 급여 단위(시급·월급…)의 모집 중 공고 급여 중간값. 표본 5건 미만이면 null. */
export function areaPayMedian(post: AlbaPost, posts: AlbaPost[]): number | null {
  if (!post.pay?.amount) return null
  const xs = posts
    .filter((p) => p.sido === post.sido && p.pay?.unit === post.pay!.unit && p.pay?.amount && p.id !== post.id)
    .map((p) => p.pay!.amount!)
  return xs.length >= 5 ? median(xs) : null
}

export function diagnose(
  a: Application,
  ctx: { post?: AlbaPost | null; posts?: AlbaPost[]; summary?: MyPage['summary']; resumes?: MyPage['resumes'] },
  now: Date = new Date(),
): Reason[] {
  const out: Reason[] = []
  const post = ctx.post ?? null

  if (post?.status === 'closed') {
    out.push({
      key: 'closed',
      title: '공고가 마감됐어요',
      detail: `원문이 ${post.closed_at ? fmtDay(post.closed_at, now) + '에 ' : ''}마감됐어요. 다른 분이 뽑혔을 가능성이 커요.`,
      action: 'close',
      actionLabel: '불합격으로 정리',
    })
  }

  if (post?.posted_at) {
    const late = daysBetween(post.posted_at, new Date(a.applied_on + 'T00:00:00'))
    if (late >= LATE_DAYS) {
      out.push({
        key: 'late',
        title: `올라온 지 ${late}일 뒤에 지원했어요`,
        detail: '알바는 보통 1~3일 안에 사람을 구해요. 새 공고가 올라오면 바로 알림을 받아 첫날 지원하는 게 가장 효과가 커요.',
        action: 'alerts',
        actionLabel: '새 알바 알림 켜기',
      })
    }
  }

  if (post && ctx.posts) {
    const med = areaPayMedian(post, ctx.posts)
    if (med && post.pay?.amount && post.pay.amount >= med * PAY_HIGH) {
      const pct = Math.round((post.pay.amount / med - 1) * 100)
      out.push({
        key: 'pay',
        title: `${post.sido} 같은 조건보다 급여가 ${pct}% 높아요`,
        detail: '급여가 높은 공고는 지원자가 몰려요. 비슷한 일을 하는 다른 공고에도 같이 내 두면 기회가 늘어요.',
        action: 'alerts',
        actionLabel: '새 알바 알림 켜기',
      })
    }
  }

  if (a.resume_id != null && ctx.summary) {
    const mine = ctx.summary.by_resume.find((r) => r.resume_id === a.resume_id)
    const better = ctx.summary.by_resume
      .filter((r) => r.resume_id != null && r.resume_id !== a.resume_id && r.doc_pass > 0)
      .sort((x, y) => y.doc_rate - x.doc_rate)[0]
    if (mine && mine.sent >= 3 && mine.doc_pass === 0 && better) {
      out.push({
        key: 'resume',
        title: `이 이력서로 낸 ${mine.sent}곳 모두 아직 연락이 없어요`,
        detail: `'${better.title}'은(는) ${better.sent}곳 중 ${better.doc_pass}곳에서 연락이 왔어요. 다음 지원은 그 이력서로 해 보세요.`,
        action: 'switch_resume',
        actionLabel: '이력서 바꾸기',
      })
    }
  }

  if (post?.status !== 'closed') {
    out.push({
      key: 'follow_up',
      title: post ? '아직 모집 중이에요' : '아직 소식이 없어요',
      detail: post
        ? '지원서를 못 봤을 수 있어요. 지원한 곳(당근 채팅·알바천국 메시지)으로 짧게 한 번 물어보세요.'
        : '한 번 정중하게 진행 상황을 물어보면 답이 오는 경우가 많아요.',
      action: 'follow_up',
      actionLabel: '문의 메시지 복사',
    })
  }

  if (a.ref_kind === 'alba') {
    out.push({
      key: 'profile',
      title: '알바 프로필 점검',
      detail: '사진, 일할 수 있는 요일·시간, 한 줄 자기소개(할 줄 아는 툴)가 채워져 있으면 연락이 더 잘 와요.',
      action: 'profile',
      actionLabel: '점검 목록 보기',
    })
  }
  return out
}

export function followUpMessage(a: Application, name: string, now: Date = new Date()): string {
  return [
    '안녕하세요.',
    `${fmtDay(a.applied_on, now)}에 '${a.title}' 공고에 지원한 ${name}입니다.`,
    '아직 모집 중이시라면 제 지원서를 한 번 확인해 주실 수 있을까요?',
    '가능한 요일·시간은 ____ 이고, 바로 시작할 수 있어요.',
    '감사합니다.',
  ].join('\n')
}

export const PROFILE_CHECKLIST = [
  '얼굴이 보이는 밝은 사진',
  '일할 수 있는 요일·시간을 구체적으로(예: 평일 18시 이후, 주말 종일)',
  '할 줄 아는 툴 한 줄(예: 엑셀 VLOOKUP, 포토샵, 프리미어)',
  '비슷한 경험 한 줄(예: 쇼핑몰 상품 등록 3개월)',
  '출근 가능한 지역·이동 시간',
]
