// Screenshots for reviewing a change (tagged @shots: `npm run e2e` leaves them out, `npm run e2e:shots` runs them):
// - every lesson 3 scene of every tale (pages 1-3, the scene, choosing, then each action's result and talk),
//   landscape and portrait, server off: story/<A-joy…>/<scene>-<orientation>.png
// - the guardian menu, landscape, server on with a few walks: guardian/<menu>.png
// Run only these:   npm run e2e:shots -- scene-shots            (story only: add -g 동화)
// Only some scenes: SHOTS_ONLY='{"sad":"*","joy":["06"]}' — per tale, "*" or the scene numbers to take.
// Saved outside the repository, in screenshots-final next to the project folder, in a folder named by SHOTS_OUT
// (default current), so a set before and after a change can be compared: SHOTS_OUT=fixed npm run e2e:shots -- …
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'
import { BACKEND, OFFLINE, ONLINE } from './ports.js'
import { DEVICE_KEY, STORAGE_KEY, emotions, onboard, openGuardian, prepare, seedSession, today, topicIds } from './helpers.js'

const folder = fileURLToPath(new URL(`../../../screenshots-final/${process.env.SHOTS_OUT || 'current'}/`, import.meta.url))

const SCENES = [
  ['01-1장', { phase: 'book', bookPage: 0 }],
  ['02-2장', { phase: 'book', bookPage: 1 }],
  ['03-3장', { phase: 'book', bookPage: 2 }],
  ['04-상황', { phase: 'situation' }],
  ['05-행동고르기', { phase: 'act' }],
  ...[0, 1].flatMap((branch) => {
    const n = 6 + branch * 5
    const at = (i, name) => String(n + i).padStart(2, '0') + '-' + name + (branch + 1)
    return [
      [at(0, '결과'), { phase: 'consequence', branch }],
      [at(1, '대화질문'), { phase: 'question', branch }],
      [at(2, '친구답'), { phase: 'reply', branch, choice: 0 }],
      [at(3, '조금더'), { phase: 'extra', branch, choice: 0 }],
      [at(4, '마무리'), { phase: 'ending', branch, choice: 0, extraChoice: 0 }],
    ]
  }),
  // The ending after the other '조금 더' choice, for each action.
  ['16-마무리1-다른말', { phase: 'ending', branch: 0, choice: 0, extraChoice: 1 }],
  ['17-마무리2-다른말', { phase: 'ending', branch: 1, choice: 0, extraChoice: 1 }],
]
const only = process.env.SHOTS_ONLY ? JSON.parse(process.env.SHOTS_ONLY) : null
const wanted = (topicId, name) => !only || only[topicId] === '*' || (only[topicId] || []).includes(name.slice(0, 2))

async function settle(page) {
  await page.evaluate(() => document.fonts.ready)
  await page.waitForFunction(() => [...document.images].every((image) => image.complete && image.naturalWidth > 0))
  await page.waitForTimeout(400)
}

for (const [index, topicId] of topicIds.entries()) {
  const letter = String.fromCharCode(65 + index)
  test(`동화 ${letter} ${topicId} 장면 @shots`, async ({ browser }, info) => {
    test.skip(Boolean(only) && !only[topicId])
    test.setTimeout(300_000)
    for (const [name, activity] of SCENES.filter(([name]) => wanted(topicId, name))) {
      const context = await browser.newContext({ ...info.project.use })
      const page = await context.newPage()
      await seedSession(page, { topicId, activity })
      await prepare(page)
      await page.goto(OFFLINE)
      await page.getByRole('button', { name: '산책 이어가기' }).click()
      await expect(page.locator('.tale-diorama')).toBeVisible()
      await settle(page)
      await page.screenshot({ path: `${folder}story/${letter}-${topicId}/${name}-${info.project.name}.png` })
      await context.close()
    }
  })
}

const daysAgo = (n) => {
  const d = new Date(today() + 'T12:00:00')
  d.setDate(d.getDate() - n)
  return d.toISOString().slice(0, 10)
}

test('보호자 메뉴 @shots', async ({ page, request }, info) => {
  test.skip(info.project.name !== 'landscape')
  test.setTimeout(180_000)
  await prepare(page)
  await page.goto(ONLINE)
  await onboard(page, { email: `shots-${Date.now()}@example.com` })
  // Walks on the server (dashboard) and stickers on the device (sticker board, report).
  const device = await page.evaluate((key) => localStorage.getItem(key), DEVICE_KEY)
  const past = [1, 3, 9, 16, 33, 40]
  for (const [i, n] of past.entries()) {
    const topicId = topicIds[i % topicIds.length]
    const walk = await (await request.post(BACKEND + '/walks', {
      data: { child_id: device, topic_id: topicId, level: 'basic', day: daysAgo(n) },
    })).json()
    const e = emotions[topicId]
    await request.post(`${BACKEND}/lessons/emotion/walks/${walk.id}/answer`, { data: { selected: [i % 3 ? e.word : e.opposite] } })
    const talk = await (await request.post(`${BACKEND}/lessons/story/walks/${walk.id}/talk`, { data: {} })).json()
    await request.post(`${BACKEND}/conversations/${talk.conversation_id}/turn`, { data: { choice_index: 0, input_mode: i % 2 ? 'voice' : 'picture' } })
    await request.post(`${BACKEND}/walks/${walk.id}/complete`)
  }
  await page.evaluate(({ key, records }) => {
    const s = JSON.parse(localStorage.getItem(key))
    s.records = records
    localStorage.setItem(key, JSON.stringify(s))
  }, { key: STORAGE_KEY, records: past.map((n, i) => ({ date: daysAgo(n), topic: emotions[topicIds[i % topicIds.length]].label })) })
  await page.reload()
  await page.getByRole('button', { name: '산책 이어가기' }).click()

  const settings = page.getByRole('dialog', { name: '보호자 설정' })
  const shot = async (name) => { await settle(page); await page.screenshot({ path: `${folder}guardian/${name}.png` }) }
  const back = async () => {
    await page.getByRole('dialog').getByRole('button', { name: '뒤로 가기' }).click()
    await expect(settings).toBeVisible()
  }

  await openGuardian(page)
  await page.getByRole('button', { name: /보호자 계정/ }).click()
  await shot('02a-보호자로그인')
  await page.getByRole('dialog', { name: '보호자 로그인' }).getByRole('button', { name: '비밀번호를 잊었어요' }).click()
  const reset = page.getByRole('dialog', { name: '비밀번호 재설정' })
  await shot('02e-비밀번호재설정')
  await reset.getByLabel('이메일 주소').fill('parent@example.com')
  await reset.getByRole('button', { name: '재설정 코드 받기' }).click()
  await expect(reset.getByRole('alert')).toBeVisible()
  await shot('02f-비밀번호재설정-메일없음')
  await reset.getByRole('button', { name: '뒤로 가기' }).click()
  await page.getByRole('dialog', { name: '보호자 로그인' }).getByRole('button', { name: '계정 만들기' }).click()
  const signup = page.getByRole('dialog', { name: '보호자 계정 만들기' })
  await shot('02b-보호자계정만들기')
  await signup.getByLabel('비밀번호 (8자 이상)').fill('forest-e2e-pass')
  await signup.getByRole('button', { name: '가입하기' }).click()
  const account = page.getByRole('dialog', { name: '보호자 계정' })
  await expect(account.getByRole('status')).toContainText('옮겼어요')
  await shot('02c-보호자계정')
  await back()
  await shot('01-설정')

  await page.getByRole('button', { name: /학습 대시보드/ }).click()
  const dashboard = page.getByRole('dialog', { name: /학습 대시보드/ })
  await expect(dashboard.locator('.dashboard-week')).toBeVisible()
  await shot('03-대시보드-주간')
  await dashboard.getByRole('button', { name: '월간' }).click()
  await expect(dashboard.locator('.dashboard-chart')).toBeVisible()
  await shot('04-대시보드-월간')
  await back()

  for (const [name, tile] of [['05-학습리포트', /학습 리포트/], ['06-스티커판', /스티커판/], ['07-숲친구', /숲 친구/], ['08-표정카드', /표정 카드/], ['09-학습진단', /학습 진단/]]) {
    await settings.getByRole('button', { name: tile }).click()
    await shot(name)
    await back()
  }
})
