import { expect, test } from '@playwright/test'
import { BACKEND, OFFLINE, ONLINE } from './ports.js'
import { completePrecheck, GUARDIAN_KEY, onboard, prepare, readStored, submitGuardianPin } from './helpers.js'

const dialog = (page, name) => page.getByRole('dialog', { name, exact: true })
const button = (view, name) => view.getByRole('button', { name, exact: true })
const password = 'forest-e2e-pass'

async function firstVisit(page, action) {
  await button(page, '시작하기').click()
  if (action) await button(dialog(page, '보호자 로그인'), action).click()
}

test('계정 없이 시작하면 보호자 이메일과 비밀번호를 거쳐 사전 체크를 진행한다', async ({ page }) => {
  await prepare(page)
  await page.goto(OFFLINE)
  await onboard(page)
  await expect(page.locator('.journey-progress')).toBeVisible()
})

test('처음이에요: 이름과 계정 정보를 입력하고 보호자 비밀번호를 설정한다', async ({ page, request }, info) => {
  const email = `first-signup-${info.project.name}-${Date.now()}@example.com`
  await prepare(page)
  await page.goto(ONLINE)
  await firstVisit(page, '회원가입')
  const signup = dialog(page, '계정 만들기')
  await signup.getByLabel('이메일', { exact: true }).fill(email)
  await signup.getByLabel('비밀번호 (8자 이상)').fill(password)
  await signup.getByLabel('비밀번호 확인').fill(password)
  await button(signup, '다음').click()
  const child = dialog(page, '아이 이름을 알려 주세요')
  await child.getByLabel('아이 이름').fill('김아름')
  await button(child, '다음').click()
  const agree = dialog(page, '개인정보 동의')
  await expect(button(agree, '가입하기')).toBeDisabled()
  await agree.getByLabel('전체 동의').check()
  await button(agree, '가입하기').click()
  await expect(dialog(page, '보호자 비밀번호').getByText('보호자 설정으로 접속할 때 사용돼요.')).toBeVisible()
  await submitGuardianPin(page)
  await expect(page.locator('main.learning-precheck h1')).toContainText('아름이에 대해 알려주세요!')
  await expect(page.locator('main.learning-precheck h1')).not.toContainText('김아름')
  await completePrecheck(page)
  // 자동 로그인 체크가 없어져 토큰은 기기에 남지 않는다. 서버 기록은 같은 계정으로 로그인해 확인한다.
  const guardian = await readStored(page, GUARDIAN_KEY)
  expect(guardian.token).toBeNull()
  const token = (await (await request.post(BACKEND + '/auth/login', { data: { email, password } })).json()).token
  await expect.poll(async () => {
    const children = await request.get(BACKEND + '/children', { headers: { Authorization: 'Bearer ' + token } })
    return (await children.json())[0]?.nickname
  }).toBe('김아름')
})

test('이미 가입했어요: 로그인하면 사전 체크로 이동하고 자동 로그인 선택을 적용한다', async ({ page, request }, info) => {
  const email = `first-login-${info.project.name}-${Date.now()}@example.com`
  expect((await request.post(BACKEND + '/auth/signup', { data: { email, password } })).ok()).toBe(true)
  await prepare(page)
  await page.goto(ONLINE)
  await firstVisit(page)
  const login = dialog(page, '보호자 로그인')
  await login.getByLabel('이메일', { exact: true }).fill(email)
  await login.getByLabel('비밀번호', { exact: true }).fill(password)
  await button(login, '로그인').click()
  await expect(page.locator('main.learning-precheck')).toBeVisible()
  await expect(dialog(page, '보호자 비밀번호')).toHaveCount(0)
  const guardian = await readStored(page, GUARDIAN_KEY)
  expect(guardian.token).toBeNull()
  expect(guardian.email).toBe(email)
  expect(await page.evaluate(() => sessionStorage.getItem('maeum-forest.report-recipient.v1'))).toBe(email)
  expect(await page.evaluate(() => JSON.stringify({ ...localStorage }) + JSON.stringify({ ...sessionStorage }))).not.toContain(password)
})
