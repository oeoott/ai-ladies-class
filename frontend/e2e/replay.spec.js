// 놀이 골라서 다시 하기: after today's walk, a feeling and then one play again from the end screen (back to it after)
// or from the entrance; recorded on the server as a replay walk of that feeling (no sticker), apart from the walks.
import { expect, test } from '@playwright/test'
import { BACKEND, ONLINE } from './ports.js'
import {
  STORAGE_KEY, emotions, newDeviceId, prepare, readStored, seedSession, startWalk, today, topicIds,
} from './helpers.js'

const topicId = topicIds[0]
const PLAYS = ['감정 탐색', '표정 거울', '동화 놀이']
const FEELINGS = ['기쁨', '슬픔', '놀람', '화남']
const feelingCards = (page) => page.getByRole('region', { name: '한 번 더 만나고 싶은 마음' }).getByRole('button', { name: /^(기쁨|슬픔|놀람|화남)$/ })
const playCards = (page) => page.getByRole('region', { name: '한 번 더 하고 싶은 놀이' }).getByRole('button', { name: /^(감정 탐색|표정 거울|동화 놀이)$/ })
const other = topicIds.find((id) => id !== topicId && emotions[id].label !== emotions[topicId].label)

test('산책 끝 화면에서 놀이 카드를 고르면 그 놀이만 하고 산책 끝 화면으로 돌아오며, 서버에는 다시 하기로 남는다', async ({ page, request }) => {
  const deviceId = newDeviceId()
  const walkId = await startWalk(request, { deviceId, topicId })
  await seedSession(page, { topicId, walkId, deviceId, activity: { phase: 'ending', branch: 0, choice: 0, extraChoice: 0 } })
  await prepare(page)
  const walks = []
  const ids = []
  page.on('request', (r) => {
    if (r.method() === 'POST' && new URL(r.url()).pathname === '/walks') walks.push(r.postDataJSON())
  })
  page.on('response', async (r) => {
    if (r.request().method() === 'POST' && new URL(r.url()).pathname === '/walks') ids.push((await r.json()).id)
  })
  await page.goto(ONLINE)
  await page.getByRole('button', { name: '산책 이어가기' }).click()
  await page.getByRole('button', { name: '동화 놀이 마치기' }).click()
  await expect(page.getByRole('heading', { name: '동화 놀이를 마쳤어요' })).toBeVisible()

  // First four feeling cards (face picture and name), then three play cards, above 산책 마치기, each at least 56px.
  const feelings = feelingCards(page)
  await expect(feelings).toHaveText(FEELINGS)
  for (const card of await feelings.all()) {
    expect((await card.boundingBox()).height).toBeGreaterThanOrEqual(56)
    await expect(card.locator('img')).toHaveJSProperty('complete', true)
    expect(await card.locator('img').evaluate((img) => img.naturalWidth)).toBeGreaterThan(0)
  }
  await feelings.filter({ hasText: emotions[other].label }).click()
  const cards = playCards(page)
  await expect(cards).toHaveText(PLAYS)
  for (const card of await cards.all()) {
    expect((await card.boundingBox()).height).toBeGreaterThanOrEqual(56)
    await expect(card.locator('img')).toHaveJSProperty('complete', true)
  }
  const finish = await page.getByRole('button', { name: '산책 마치기' }).boundingBox()
  expect((await cards.first().boundingBox()).y).toBeLessThan(finish.y)
  // ← 뒤로 goes back to the feelings; the end screen has nothing to go back to before them.
  await page.getByRole('button', { name: '뒤로', exact: true }).click()
  await expect(feelingCards(page)).toHaveText(FEELINGS)
  await expect(page.getByRole('button', { name: '뒤로', exact: true })).toHaveCount(0)
  await feelingCards(page).filter({ hasText: emotions[other].label }).click()

  await playCards(page).nth(1).click()
  await expect(page.getByRole('heading', { name: '표정을 따라 해 봐요' })).toBeVisible()
  const way = emotions[other].practice.expression[0]
  await page.getByRole('button', { name: '표정 연습 마쳤어요' }).click()
  await page.getByRole('button', { name: way.action }).click()
  await page.getByRole('button', { name: '친구의 답 보기' }).click()
  await page.getByRole('button', { name: '연습 마치기' }).click()
  await expect(page.getByRole('heading', { name: '표정 거울을 마쳤어요' })).toBeVisible()
  await page.getByRole('button', { name: '놀이 마치기' }).click()

  // Back on the end screen, still one sticker for today.
  await expect(page.getByRole('heading', { name: '동화 놀이를 마쳤어요' })).toBeVisible()
  const stored = await readStored(page, STORAGE_KEY)
  expect(stored.replay).toBeNull()
  expect(stored.records).toEqual([{ date: today(), topic: emotions[topicId].label }])
  expect(walks).toEqual([expect.objectContaining({ topic_id: other, replay: true, replay_step: 1 })])
  await expect.poll(async () => {
    if (!ids.length) return null
    const walk = await (await request.get(`${BACKEND}/walks/${ids[0]}`)).json()
    return [walk.topic_id, walk.replay, walk.replay_step, walk.status]
  }).toEqual([other, true, 1, 'completed'])
})

test('다시 들어왔을 때 첫 화면에서 산책 이어가기 옆 놀이 골라서 하기로 놀이 하나를 고른다', async ({ page }) => {
  await seedSession(page, { topicId, step: 1, activity: {} })
  await prepare(page)
  await page.goto(ONLINE)
  const pick = page.getByRole('button', { name: '놀이 골라서 하기' })
  const resume = page.getByRole('button', { name: '산책 이어가기' })
  await expect(pick).toBeVisible()
  const [pickBox, resumeBox] = [await pick.boundingBox(), await resume.boundingBox()]
  expect(pickBox.height).toBeGreaterThanOrEqual(56)
  expect(Math.abs(pickBox.y - resumeBox.y)).toBeLessThan(2) // beside it
  // Hover keeps the light card; only the border gets a little darker (the devices here are touch, so the rule
  // itself is read from the stylesheet).
  expect(await pick.evaluate((el) => getComputedStyle(el).borderTopColor)).toBe('rgb(194, 167, 118)')
  const hover = await page.evaluate(() => {
    const rules = (list) => [...list].flatMap((r) => [r, ...(r.cssRules ? rules(r.cssRules) : [])])
    const rule = [...document.styleSheets].flatMap((sheet) => rules(sheet.cssRules))
      .find((r) => r.selectorText === '.entrance-button.is-secondary:not([aria-disabled]):hover')
    return rule && [rule.style.backgroundColor, rule.style.borderColor]
  })
  expect(hover).toEqual(['rgb(255, 246, 223)', 'rgb(164, 151, 112)'])
  await pick.click()
  await expect(pick).toHaveAttribute('aria-expanded', 'true')
  // ← 뒤로 on the feelings closes the cards.
  await expect(feelingCards(page)).toHaveText(FEELINGS)
  await page.getByRole('button', { name: '뒤로', exact: true }).click()
  await expect(pick).toHaveAttribute('aria-expanded', 'false')
  await pick.click()
  await feelingCards(page).filter({ hasText: emotions[other].label }).click()
  await expect(playCards(page)).toHaveText(PLAYS)
  await playCards(page).nth(2).click()
  await expect(page.getByRole('heading', { name: '동화 놀이를 마쳤어요' })).toHaveCount(0)
  const stored = await readStored(page, STORAGE_KEY)
  expect(stored.replay).toMatchObject({ step: 2, topicId: other, back: { page: 'lesson', step: 1 } }) // the open walk is kept
  expect(stored.step).toBe(2)
})
