// Guardian consent (PRIVACY_CONSENT_REQUIRED on) and, with it, email verification. The e2e server runs with
// both off, so the routes that change when they are on answer here the way the server does then
// (backend/app/routers/auth.py, children.py); everything else is the real server.
import { expect, test } from '@playwright/test'
import { ONLINE } from './ports.js'
import { PIN, onboard, openGuardian, prepare } from './helpers.js'

const PASSWORD = 'forest-e2e-pass'
const VERSION = 'draft-v1'
// The guardian button and PIN, without waiting for the settings (consent may come instead).
async function unlock(page) {
  await page.getByRole('button', { name: '보호자', exact: true }).click()
  const gate = page.getByRole('dialog', { name: '보호자 비밀번호' })
  await gate.getByLabel('비밀번호 (숫자 4자리)').fill(PIN)
  await gate.getByRole('button', { name: '열기' }).click()
}
const json = (route, status, body) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) })

// The server with consent required: GET/POST /auth/consent, and no child profile before consent.
export async function requireConsent(page) {
  const state = { accepted: false }
  await page.route('**/auth/consent', (route) => {
    if (route.request().method() === 'POST') {
      state.accepted = true
      return json(route, 200, { version: VERSION, accepted: true, accepted_at: '2026-12-03T00:00:00Z', required: true })
    }
    return json(route, 200, { version: VERSION, accepted: state.accepted, accepted_at: null, required: true })
  })
  await page.route('**/children', (route) => (
    route.request().method() === 'POST' && !state.accepted
      ? json(route, 403, { detail: { code: 'GENERAL_CONSENT_REQUIRED', message: '먼저 개인정보 처리에 동의해 주세요.' } })
      : route.fallback()
  ))
  return state
}

test('가입 → 인증 → 동의 → 대시보드: 필수 항목에 체크해야 동의하고 시작이 켜진다', async ({ page }) => {
  const email = `consent-${Date.now()}@example.com`
  await page.route('**/auth/signup', async (route) => {
    await route.fetch() // the account is made on the real server
    await json(route, 201, { email, verification_required: true, message: '인증 이메일을 확인해 주세요.' })
  })
  await page.route('**/auth/verify-email', (route) => json(route, 200, { message: '이메일 인증이 완료되었어요.' }))
  await requireConsent(page)

  await prepare(page)
  await page.goto(ONLINE)
  await onboard(page, { email })
  await openGuardian(page)
  await page.getByRole('button', { name: /보호자 계정/ }).click()
  await page.getByRole('dialog', { name: '보호자 로그인' }).getByRole('button', { name: '계정 만들기' }).click()
  const signup = page.getByRole('dialog', { name: '보호자 계정 만들기' })
  await signup.getByLabel('비밀번호 (8자 이상)').fill(PASSWORD)
  await signup.getByRole('button', { name: '가입하기' }).click()

  const verify = page.getByRole('dialog', { name: '이메일 인증' })
  await verify.getByLabel('인증 코드 (6자리 숫자)').fill('123456')
  await verify.getByRole('button', { name: '인증하기' }).click()

  // Signed in, not agreed yet: the consent screen comes first.
  const consent = page.getByRole('dialog', { name: '개인정보 수집·이용 동의' })
  await expect(consent).toBeVisible()
  const start = consent.getByRole('button', { name: '동의하고 시작' })
  await expect(start).toBeDisabled()
  await consent.getByRole('button', { name: '자세히 보기' }).click()
  await expect(consent.locator('.forest-consent-detail')).toHaveText(`동의 문서 버전 ${VERSION}`)
  await consent.getByLabel('[필수] 개인정보 수집·이용 동의').check()
  await expect(start).toBeEnabled()
  await consent.getByLabel('[필수] 개인정보 수집·이용 동의').uncheck()
  await expect(start).toBeDisabled()
  await consent.getByLabel('[필수] 개인정보 수집·이용 동의').check()
  await start.click()

  // The child profile is made after consent; the dashboard opens instead of '아이 정보를 불러올 수 없어요'.
  const settings = page.getByRole('dialog', { name: '보호자 설정' })
  await expect(settings).toBeVisible()
  await settings.getByRole('button', { name: /학습 대시보드/ }).click()
  const dashboard = page.getByRole('dialog', { name: '학습 대시보드' })
  await expect(dashboard.locator('.dashboard-nav')).toBeVisible()
  await expect(dashboard).not.toContainText('아이 정보를 불러올 수 없어요')
})

test('동의하지 않은 채 메뉴를 다시 열면 동의 화면이 다시 뜬다 (설정이 꺼진 서버에서는 뜨지 않는다)', async ({ page }) => {
  const email = `consent-again-${Date.now()}@example.com`
  const state = await requireConsent(page)
  await prepare(page)
  await page.goto(ONLINE)
  await onboard(page, { email })
  await openGuardian(page)
  await page.getByRole('button', { name: /보호자 계정/ }).click()
  await page.getByRole('dialog', { name: '보호자 로그인' }).getByRole('button', { name: '계정 만들기' }).click()
  const signup = page.getByRole('dialog', { name: '보호자 계정 만들기' })
  await signup.getByLabel('비밀번호 (8자 이상)').fill(PASSWORD)
  await signup.getByRole('button', { name: '가입하기' }).click()
  const consent = page.getByRole('dialog', { name: '개인정보 수집·이용 동의' })
  await expect(consent).toBeVisible()
  await consent.getByRole('button', { name: '닫기' }).click()

  await unlock(page)
  await expect(consent).toBeVisible()
  expect(state.accepted).toBe(false)

  // Setting off (required: false): the menu opens as before.
  await page.unroute('**/auth/consent')
  await consent.getByRole('button', { name: '닫기' }).click()
  await openGuardian(page)
  await expect(page.getByRole('dialog', { name: '보호자 설정' })).toBeVisible()
  await expect(consent).toHaveCount(0)
})
