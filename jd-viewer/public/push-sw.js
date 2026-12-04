/* 웹 푸시 수신 — backend features/integrations/webpush.py 가 보낸 알림을 띄운다. 캐시·오프라인 기능은 없다(알림만). */
self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()))

self.addEventListener('push', (e) => {
  let m = {}
  try {
    m = e.data ? e.data.json() : {}
  } catch {
    m = { title: '새 알림', body: e.data ? e.data.text() : '' }
  }
  // 열려 있는 화면에 알린다 — 오른쪽 아래 팝업·메시지함이 바로 갱신된다
  self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((list) => list.forEach((c) => c.postMessage({ type: 'push', kind: m.kind })))
  e.waitUntil(
    self.registration.showNotification(m.title || '새 알림', {
      body: m.body || '',
      icon: '/favicon.png',
      badge: '/favicon.png',
      tag: m.kind || 'jobseeker',
      data: { url: m.url || '/me' },
    }),
  )
})

self.addEventListener('notificationclick', (e) => {
  e.notification.close()
  const url = new URL(e.notification.data?.url || '/me', self.location.origin).href
  e.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((list) => {
      for (const c of list) {
        if (c.url.startsWith(self.location.origin) && 'focus' in c) {
          c.navigate(url)
          return c.focus()
        }
      }
      return self.clients.openWindow(url)
    }),
  )
})
