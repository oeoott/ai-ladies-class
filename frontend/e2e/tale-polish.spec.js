// Lesson 3 details (server off): when the friend waves, the sad bow, where 구름이 goes at the end, the child's
// own words, and sizes for small hands, landscape and portrait.
import { expect, test } from '@playwright/test'
import { OFFLINE } from './ports.js'
import { friendFace, prepare, seedSession, tales, topicIds } from './helpers.js'

async function open(page, topicId, activity, friendId) {
  await seedSession(page, { topicId, activity })
  if (friendId) {
    await page.addInitScript((id) => {
      const key = 'maeum-forest.walk.v1'
      const session = JSON.parse(localStorage.getItem(key))
      if (session.friendId !== id) localStorage.setItem(key, JSON.stringify({ ...session, friendId: id }))
    }, friendId)
  }
  await prepare(page)
  await page.goto(OFFLINE)
  await page.getByRole('button', { name: '산책 이어가기' }).click()
  await expect(page.locator('.tale-diorama')).toBeVisible()
}

// A fresh context per scene: the seeded session is written only into empty storage.
async function fresh(browser, info) {
  const context = await browser.newContext({ ...info.project.use })
  return [context, await context.newPage()]
}

test('손 흔들기는 인사 장면만: 동화 첫 장면과 놀람 "작게 손을 흔들자." 마무리, 나머지는 listen/nod', async ({ browser }, info) => {
  for (const topicId of topicIds) {
    const [context, page] = await fresh(browser, info)
    await open(page, topicId, { phase: 'book', bookPage: 0 })
    await expect(friendFace(page), topicId).toHaveAttribute('data-gesture', 'speak')
    // 놀람 has one more sentence after its last page (finalPageReaction): '다음 문장'.
    const labels = ['다음 장', '다음 장', ...(tales[topicId].finalPageReaction ? ['다음 문장'] : []), '장면 살펴보기']
    for (const label of labels) {
      await page.getByRole('button', { name: label, exact: true }).click()
      await expect(friendFace(page), topicId).toHaveAttribute('data-gesture', 'nod')
    }
    await context.close()
  }
  const [context, page] = await fresh(browser, info)
  await open(page, 'surprise', { phase: 'extra', branch: 0, choice: 0 })
  await page.getByRole('button', { name: '작게 손을 흔들자.' }).click()
  await expect(friendFace(page)).toHaveAttribute('data-gesture', 'speak')
  await context.close()
})

test('다른 마무리와 기쁨 "같이 놀자!" 답에서는 손을 흔들지 않는다', async ({ page }) => {
  await open(page, 'joy', { phase: 'question', branch: 0 })
  await page.getByRole('button', { name: '같이 놀자!' }).click()
  await expect(friendFace(page)).toHaveAttribute('data-gesture', 'nod')
  await expect(page.locator('.tale-cast .edu-character-paw')).toHaveCount(0)
  // The next question follows by itself after the reply.
  await page.getByRole('button', { name: tales.joy.talk.extra[0] }).click()
  await expect(friendFace(page)).toHaveAttribute('data-gesture', 'nod')
})

for (const friendId of ['lion', 'rabbit', 'bear']) {
  test(`슬픔 표정에서는 머리만 살짝 숙인다 (${friendId}, 동작 줄이기에서도)`, async ({ browser }, info) => {
    const context = await browser.newContext({ ...info.project.use, reducedMotion: 'reduce' })
    const page = await context.newPage()
    await open(page, 'sad', { phase: 'book', bookPage: 2 }, friendId) // 3장: "블록이 와르르!" sad face
    await expect(friendFace(page)).toHaveAttribute('data-feeling', 'sad')
    const head = page.locator('.tale-cast [data-bowed] .edu-character-bowed')
    await expect(head).toHaveCount(1)
    // Pressed towards the neck line (a fixed transform, so it holds with reduced motion).
    expect(await head.getAttribute('transform')).toMatch(/scale\(1 0\.9\d*\)/)
    // Upright again with another face.
    await page.getByRole('button', { name: '장면 살펴보기' }).click()
    await page.getByRole('button', { name: '내가 해 보기' }).click()
    await page.getByRole('button', { name: tales.sad.actions[1].label }).click() // 함께 다시 쌓을까? → joy
    await expect(friendFace(page)).toHaveAttribute('data-feeling', 'joy')
    await expect(page.locator('.tale-cast [data-bowed]')).toHaveCount(0)
    await context.close()
  })
}

test('화남 마무리: 구름이는 앞의 선택과 상관없이 마무리 문장대로 (① 미끄럼틀 앞, ② 계단 쪽)', async ({ browser }, info) => {
  const places = {}
  for (const branch of [0, 1]) {
    for (const extraChoice of [0, 1]) {
      const context = await browser.newContext({ ...info.project.use })
      const page = await context.newPage()
      await open(page, 'anger', { phase: 'ending', branch, choice: 0, extraChoice })
      await expect(page.locator('.tale-diorama')).toHaveAttribute('data-ending', String(extraChoice))
      await expect(page.locator('.edu-story')).toContainText(tales.anger.talk.ends[extraChoice].slice(-10))
      const box = await page.locator('.tale-cloud-friend').boundingBox()
      places[`${branch}-${extraChoice}`] = [Math.round(box.x), Math.round(box.y)]
      await context.close()
    }
  }
  expect(places['0-0']).toEqual(places['1-0']) // the ending sentence decides, not the action
  expect(places['0-1']).toEqual(places['1-1'])
  expect(places['0-0']).not.toEqual(places['0-1'])
})

test('내 말풍선은 카드 아래쪽에 본문 크기 이상으로, 선택지는 18px 이상, 선택지·버튼은 56px 이상', async ({ browser }, info) => {
  const [context, page] = await fresh(browser, info)
  await open(page, 'sad', { phase: 'question', branch: 0 })
  const screen = page.viewportSize()
  // The friend's words quoted in the question are in the bubble too.
  await expect(page.locator('.tale-speech')).toHaveText('속상했어.')
  const choices = page.getByRole('group', { name: '친구에게 보낼 말' }).getByRole('button')
  for (const choice of await choices.all()) {
    expect(parseFloat(await choice.evaluate((el) => getComputedStyle(el).fontSize))).toBeGreaterThanOrEqual(18)
    expect((await choice.boundingBox()).height).toBeGreaterThanOrEqual(56)
  }
  await expect(page.getByRole('button', { name: '말로 답하기' })).toHaveCSS('min-height', '56px')
  // Before answering: my bubble waits empty, dashed.
  await expect(page.locator('.edu-talk-mine.is-empty')).toHaveCount(1)
  await choices.first().click()

  // My words in my bubble (with the child's face), at least 18px; the friend's reply in the friend's bubble.
  const said = page.locator('.edu-talk-mine')
  await expect(said.locator('.edu-talk-words')).toHaveText(tales.sad.talk.choices[0])
  expect(parseFloat(await said.locator('.edu-talk-words').evaluate((el) => getComputedStyle(el).fontSize))).toBeGreaterThanOrEqual(18)
  const [saidBox, paper] = await Promise.all([said.boundingBox(), page.locator('.edu-paper').boundingBox()])
  // The buttons below it in one row, at least 56px: 말로 답하기 (main) and 그만할래요.
  const stop = page.getByRole('button', { name: '그만할래요' })
  await expect(stop).toHaveClass(/edu-secondary/)
  const stopBox = await stop.boundingBox()
  expect(stopBox.height).toBeGreaterThanOrEqual(56)
  expect(saidBox.y + saidBox.height).toBeLessThanOrEqual(stopBox.y)
  // Nothing left over under the buttons: the card ends with them, on the screen.
  expect(paper.y + paper.height - (stopBox.y + stopBox.height)).toBeLessThan(48)
  expect(paper.y + paper.height).toBeLessThanOrEqual(screen.height)

  await context.close()
  const [next, again] = await fresh(browser, info)
  await open(again, 'joy', { phase: 'consequence', branch: 0 })
  const other = again.getByRole('button', { name: '다른 방법 해 보기' })
  await expect(other).toHaveClass(/edu-secondary/)
  // The result scene: the same row, 친구와 대화하기 then 다른 방법 해 보기.
  const [talkBox, otherBox] = [await again.getByRole('button', { name: '친구와 대화하기' }).boundingBox(), await other.boundingBox()]
  expect(otherBox.height).toBeGreaterThanOrEqual(56)
  expect(Math.abs(talkBox.y - otherBox.y)).toBeLessThan(1)
  expect(Math.abs(talkBox.height - otherBox.height)).toBeLessThan(1)
  await next.close()
})

test('마무리는 동화 놀이 마치기 하나(다른 상황에서도 해 보기는 꺼 둠), 좁은 카드(휴대폰 가로)에서는 대화 버튼 둘이 한 줄로 카드 안에서 모두 보인다', async ({ browser }, info) => {
  const [context, page] = await fresh(browser, info)
  await open(page, 'joy', { phase: 'ending', branch: 0, choice: 0, extraChoice: 0 })
  const finish = page.getByRole('button', { name: '동화 놀이 마치기' })
  await expect(page.getByRole('button', { name: '다른 상황에서도 해 보기' })).toHaveCount(0)
  const [finishBox, title, endCard] = [await finish.boundingBox(),
    await page.locator('.edu-paper h1').boundingBox(), await page.locator('.edu-paper').boundingBox()]
  expect(Math.abs(finishBox.x - title.x)).toBeLessThan(2)
  expect(finishBox.height).toBeGreaterThanOrEqual(56)
  expect(endCard.y + endCard.height - (finishBox.y + finishBox.height)).toBeLessThan(48)
  await context.close()

  // A phone held sideways: the talk's two buttons side by side in one row, inside the card on the screen.
  const phone = await browser.newContext({ ...info.project.use, viewport: { width: 932, height: 430 } })
  const small = await phone.newPage()
  await open(small, 'sad', { phase: 'question', branch: 0 })
  const paper = small.locator('.edu-paper')
  const [mainBox, stopBox, paperBox] = [await small.getByRole('button', { name: '말로 답하기' }).boundingBox(),
    await small.getByRole('button', { name: '그만할래요' }).boundingBox(), await paper.boundingBox()]
  expect(Math.abs(mainBox.y - stopBox.y)).toBeLessThan(1) // one row
  expect(stopBox.x).toBeGreaterThan(mainBox.x + mainBox.width)
  expect(paperBox.y + paperBox.height).toBeLessThanOrEqual(430) // the card stays on the screen
  // Every button can be reached inside the card (it scrolls inside itself when too tall).
  for (const name of ['말로 답하기', '그만할래요']) {
    const button = small.getByRole('button', { name })
    await button.scrollIntoViewIfNeeded()
    await expect(button).toBeInViewport()
  }
  expect(await small.evaluate(() => document.documentElement.scrollHeight - innerHeight)).toBeLessThanOrEqual(0)
  await phone.close()
})

test('슬픔 질문의 "속상했어." 말풍선은 "곁에서 쉴까?" 쪽에만, "함께 다시 쌓을까?" 쪽에는 없다', async ({ browser }, info) => {
  for (const [branch, shown] of [[0, true], [1, false]]) {
    const [context, page] = await fresh(browser, info)
    await open(page, 'sad', { phase: 'question', branch })
    await expect(page.locator('.edu-prompt')).toHaveText(tales.sad.talk.ask.replaceAll('{친구}', '라온'))
    if (shown) await expect(page.locator('.tale-speech')).toHaveText('속상했어.')
    else await expect(page.locator('.tale-speech')).toHaveCount(0)
    await context.close()
  }
})
