/**
 * 웹 푸시 — 이 브라우저를 알림 받을 기기로 등록/해제한다. 서버가 직접 보낸다(무료, 카카오·문자 없음).
 * 서비스 워커는 `public/push-sw.js`(알림만, 캐시 없음). https 또는 localhost 에서만 된다.
 * 아이폰은 사이트를 '홈 화면에 추가'해서 연 경우에만(iOS 16.4+) 된다.
 */
const BASE = '/api/account/integrations/web_push'

export type PushSupport = 'ok' | 'insecure' | 'unsupported' | 'ios-needs-home' | 'denied'

export function pushSupport(): PushSupport {
  if (typeof window === 'undefined') return 'unsupported'
  if (!window.isSecureContext) return 'insecure'
  const ios = /iPhone|iPad|iPod/.test(navigator.userAgent)
  const standalone = window.matchMedia?.('(display-mode: standalone)').matches || (navigator as { standalone?: boolean }).standalone
  if (ios && !standalone) return 'ios-needs-home'
  if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) return 'unsupported'
  if (Notification.permission === 'denied') return 'denied'
  return 'ok'
}

export const PUSH_SUPPORT_TEXT: Record<Exclude<PushSupport, 'ok'>, string> = {
  insecure: '보안 연결(https)에서만 알림을 켤 수 있어요.',
  unsupported: '이 브라우저는 알림을 받을 수 없어요. 크롬이나 엣지에서 열어 주세요.',
  'ios-needs-home': '아이폰은 공유 버튼 → 홈 화면에 추가 → 그 아이콘으로 열면 알림을 켤 수 있어요.',
  denied: '브라우저에서 이 사이트 알림이 차단돼 있어요. 주소창 왼쪽 자물쇠 → 알림 → 허용으로 바꿔 주세요.',
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const r = await fetch(BASE + path, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body ?? {}),
  }).catch(() => null)
  if (!r) throw new Error('서버에 연결할 수 없어요')
  const data = await r.json().catch(() => null)
  if (!r.ok) throw new Error(data?.detail?.error ?? `요청이 실패했어요(${r.status})`)
  return data as T
}

function keyBytes(b64: string): Uint8Array<ArrayBuffer> {
  const s = atob((b64 + '='.repeat((4 - (b64.length % 4)) % 4)).replace(/-/g, '+').replace(/_/g, '/'))
  const out = new Uint8Array(new ArrayBuffer(s.length))
  for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i)
  return out
}

function deviceLabel(): string {
  const ua = navigator.userAgent
  const os = /Android/.test(ua) ? '안드로이드' : /iPhone|iPad/.test(ua) ? '아이폰' : /Windows/.test(ua) ? '윈도우' : /Mac/.test(ua) ? '맥' : '기기'
  const br = /Edg\//.test(ua) ? '엣지' : /Chrome\//.test(ua) ? '크롬' : /Safari\//.test(ua) ? '사파리' : /Firefox\//.test(ua) ? '파이어폭스' : '브라우저'
  return `${os} ${br}`
}

async function registration() {
  return navigator.serviceWorker.register('/push-sw.js', { scope: '/' })
}

/** 이 브라우저가 이미 구독 중이면 그 주소. */
export async function currentEndpoint(): Promise<string | null> {
  if (pushSupport() !== 'ok' && pushSupport() !== 'denied') return null
  const reg = await navigator.serviceWorker.getRegistration('/')
  const sub = await reg?.pushManager.getSubscription()
  return sub?.endpoint ?? null
}

export async function subscribeThisDevice<T>(): Promise<T> {
  const perm = await Notification.requestPermission()
  if (perm !== 'granted') throw new Error('알림을 허용해야 받을 수 있어요.')
  const r = await fetch(BASE + '/key', { credentials: 'same-origin' })
  if (!r.ok) throw new Error('알림 키를 받지 못했어요.')
  const { public_key } = (await r.json()) as { public_key: string }
  const reg = await registration()
  await navigator.serviceWorker.ready
  let sub = await reg.pushManager.getSubscription()
  if (sub) await sub.unsubscribe() // 서버 키가 바뀌었을 수 있다 — 새로 받는다
  sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(public_key) })
  const j = sub.toJSON() as { endpoint: string; keys: { p256dh: string; auth: string } }
  return post<T>('/subscribe', { endpoint: j.endpoint, p256dh: j.keys.p256dh, auth: j.keys.auth, label: deviceLabel() })
}

export async function unsubscribeDevice<T>(endpoint: string): Promise<T> {
  const reg = await navigator.serviceWorker?.getRegistration('/')
  const sub = await reg?.pushManager.getSubscription()
  if (sub?.endpoint === endpoint) await sub.unsubscribe()
  return post<T>('/unsubscribe', { endpoint })
}

export function sendTest<T>(): Promise<T> {
  return post<T>('/test', {})
}
