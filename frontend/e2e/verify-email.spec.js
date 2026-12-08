// Email verification (EMAIL_VERIFICATION_REQUIRED on). The e2e server runs with it off, so these tests answer
// sign-up, sign-in and the code routes the way the server does when it is on (backend/app/routers/auth.py);
// the account itself is made on the real server, so the sign-in after the code gets a real token.
import { expect, test } from '@playwright/test'
import { ONLINE } from './ports.js'
import { onboard, openGuardian, prepare } from './helpers.js'

const PASSWORD = 'forest-e2e-pass'
const json = (route, status, body) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) })
const wrong = { detail: { code: 'INVALID_CODE', message: '인증 코드가 맞지 않아요.' } }

async function openSignUp(page, email) {
  await prepare(page)
  await page.goto(ONLINE)
  await onboard(page, { email })
  await openGuardian(page)
  await page.getByRole('button', { name: /보호자 계정/ }).click()
  await page.getByRole('dialog', { name: '보호자 로그인' }).getByRole('button', { name: '계정 만들기' }).click()
  return page.getByRole('dialog', { name: '보호자 계정 만들기' })
}

test('가입하면 인증 화면으로: 6자리 코드를 넣으면 바로 로그인하고 설정으로, 비밀번호는 저장하지 않는다', async ({ page }) => {
  const email = `verify-${Date.now()}@example.com`
  // Sign-up: made on the real server, answered like the server with verification on (no token).
  await page.route('**/auth/signup', async (route) => {
    await route.fetch()
    await json(route, 201, { email, verification_required: true, message: '인증 이메일을 확인해 주세요.' })
  })
  const sentCodes = []
  await page.route('**/auth/verify-email', (route) => {
    const body = route.request().postDataJSON()
    sentCodes.push(body)
    return body.token === '123456' ? json(route, 200, { message: '이메일 인증이 완료되었어요.' }) : json(route, 400, wrong)
  })

  const signup = await openSignUp(page, email)
  await signup.getByLabel('비밀번호 (8자 이상)').fill(PASSWORD)
  await signup.getByRole('button', { name: '가입하기' }).click()

  const verify = page.getByRole('dialog', { name: '이메일 인증' })
  await expect(verify).toContainText(`${email}로 보낸 6자리 코드를 입력해 주세요.`)
  // The code was just mailed: 메일 다시 받기 waits 60 seconds.
  await expect(verify.getByRole('button', { name: /메일 다시 받기 \(\d+초\)/ })).toBeDisabled()
  const code = verify.getByLabel('인증 코드 (6자리 숫자)')
  await expect(code).toHaveAttribute('inputmode', 'numeric')
  await code.fill('111111')
  await verify.getByRole('button', { name: '인증하기' }).click()
  await expect(verify.getByRole('alert')).toHaveText('코드가 맞지 않아요. 메일의 6자리 숫자를 확인해 주세요.')

  // The password is only in memory while this screen is open.
  const stored = await page.evaluate(() => JSON.stringify({ ...localStorage }) + JSON.stringify({ ...sessionStorage }))
  expect(stored).not.toContain(PASSWORD)

  await code.fill(' 123456 ')
  await verify.getByRole('button', { name: '인증하기' }).click()
  await expect(page.getByRole('dialog', { name: '보호자 설정' })).toBeVisible()
  await expect(page.getByRole('button', { name: /보호자 계정/ })).toContainText(email)
  expect(sentCodes.at(-1)).toEqual({ email, password: PASSWORD, token: '123456' })
  const after = await page.evaluate(() => JSON.stringify({ ...localStorage }) + JSON.stringify({ ...sessionStorage }))
  expect(after).not.toContain(PASSWORD)
})

test('인증 전에 로그인하면(403) 같은 인증 화면: 메일 다시 받기는 60초 쉬고, 429와 다시 받을 코드를 안내한다', async ({ page }) => {
  const email = `verify-login-${Date.now()}@example.com`
  await page.route('**/auth/login', (route) => json(route, 403, { detail: '이메일 인증을 먼저 완료해 주세요.' }))
  let resends = 0
  await page.route('**/auth/resend-verification', (route) => {
    resends += 1
    return resends === 1
      ? json(route, 200, { message: '인증 이메일을 다시 보냈어요.' })
      : json(route, 429, { detail: '잠시 후 인증 이메일을 다시 요청해 주세요.' })
  })
  await page.route('**/auth/verify-email', (route) => (
    json(route, 400, { detail: { code: 'CODE_EXPIRED', message: '코드를 다시 받아 주세요.' } })
  ))

  await page.clock.install() // flows as usual; moved ahead below to end the 60-second wait
  await prepare(page)
  await page.goto(ONLINE)
  await onboard(page, { email })
  await openGuardian(page)
  await page.getByRole('button', { name: /보호자 계정/ }).click()
  const login = page.getByRole('dialog', { name: '보호자 로그인' })
  await login.getByLabel('비밀번호', { exact: true }).fill(PASSWORD)
  await login.getByRole('button', { name: '로그인' }).click()

  const verify = page.getByRole('dialog', { name: '이메일 인증' })
  await expect(verify).toContainText(`${email}로 보낸 6자리 코드를 입력해 주세요.`)
  const again = verify.getByRole('button', { name: /메일 다시 받기/ })
  await expect(again).toBeEnabled() // nothing was mailed for a sign-in
  await again.click()
  await expect(verify.getByRole('status')).toHaveText('메일을 다시 보냈어요.')
  await expect(again).toBeDisabled()
  await expect(again).toHaveText(/메일 다시 받기 \(\d+초\)/)

  await verify.getByLabel('인증 코드 (6자리 숫자)').fill('123456')
  await verify.getByRole('button', { name: '인증하기' }).click()
  await expect(verify.getByRole('alert')).toHaveText('코드를 다시 받아 주세요.')
  await expect(again).toHaveClass(/forest-panel-secondary/)

  // 429 from the server (another device asked a moment ago): said in words, not as a connection problem.
  await page.clock.runFor(61_000)
  await expect(again).toBeEnabled()
  await again.click()
  await expect(verify.getByRole('alert')).toHaveText('메일은 1분에 한 번 받을 수 있어요. 잠시 뒤 다시 눌러 주세요.')

  // ← goes back to the sign-in screen.
  await verify.getByRole('button', { name: '뒤로 가기' }).click()
  await expect(login).toBeVisible()
})
