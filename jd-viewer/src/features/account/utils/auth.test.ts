import { describe, expect, it } from 'vitest'
import { isProviderUrl, oauthErrorText, pwLength, safeNext } from './auth'

describe('safeNext', () => {
  it.each(['/\\evil.com', '//evil.com', '/login', '/signup/social', 'https://x', '/api/x', '/me\\x', '', null, '/a b'])(
    'rejects %s',
    (v) => {
      expect(safeNext(v)).toBe('/me')
    },
  )
  it('keeps inner paths', () => {
    expect(safeNext('/jobs/1?x=2')).toBe('/jobs/1?x=2')
    expect(safeNext('/me?tab=account')).toBe('/me?tab=account')
  })
  it('rejects too long', () => {
    expect(safeNext('/' + 'a'.repeat(300))).toBe('/me')
  })
})

describe('oauth helpers', () => {
  it('maps known codes and hides unknown', () => {
    expect(oauthErrorText('cancelled')).toBe('로그인을 취소했어요')
    expect(oauthErrorText('<script>')).toBe(oauthErrorText('failed'))
    expect(oauthErrorText(null)).toBe('')
  })
  it('only follows provider https urls', () => {
    expect(isProviderUrl('https://accounts.google.com/o/oauth2/v2/auth?x=1')).toBe(true)
    expect(isProviderUrl('https://kauth.kakao.com/oauth/authorize')).toBe(true)
    expect(isProviderUrl('http://kauth.kakao.com/oauth/authorize')).toBe(false)
    expect(isProviderUrl('https://evil.example/')).toBe(false)
    expect(isProviderUrl('javascript:alert(1)')).toBe(false)
  })
  it('counts code points after NFKC', () => {
    expect(pwLength('😀😀')).toBe(2)
    expect(pwLength('ＡＢ')).toBe(2)
  })
})
