// Server off (VITE_API_URL empty): first visit to the sticker board on local data only.
import { expect, test } from '@playwright/test'
import { OFFLINE } from './ports.js'
import {
  emotionLesson, emotions, finishTalk, friendFace, friendLine, mirrorLesson, onboard, openGuardian, placement,
  prepare, readStored, replyButton, saidNote, saidText, seedSession, STORAGE_KEY, storyToTalk, tales, today, topicIds,
} from './helpers.js'

test('서버 없이 첫 방문부터 스티커판까지 진행한다', async ({ page }) => {
  const requests = []
  page.on('request', (request) => {
    if (!request.url().startsWith(OFFLINE) && !request.url().startsWith('data:')) requests.push(request.url())
  })
  await prepare(page)
  await page.goto(OFFLINE)
  await expect(page).toHaveTitle('두들 · 오늘의 감정 산책')
  await expect(page.getByRole('heading', { name: '두들', exact: true })).toBeVisible()

  const topicId = topicIds[0] // a new session starts with the first emotion in emotions.json
  const talk = tales[topicId].talk
  await onboard(page)
  await placement(page, { hint: true }) // a hint in the level test → basic lesson
  await emotionLesson(page, topicId, 'basic')
  await mirrorLesson(page, topicId)
  await storyToTalk(page, topicId, 1)

  // The built-in script answers; the friend speaks with that line's expression.
  await replyButton(page, talk.choices[1]).click()
  await expect(friendLine(page)).toHaveText(talk.replies[1])
  await expect(saidNote(page)).toHaveText(saidText(talk.choices[1]))
  await expect(friendFace(page)).toHaveAttribute('data-feeling', talk.replyExpressions[1])
  await expect(friendFace(page)).toHaveAttribute('data-gesture', 'nod') // the paw waves only when greeting

  // The ending: 다른 상황에서도 해 보기 next to 동화 놀이 마치기, then back to the ending.
  await finishTalk(page, topicId, 1, async () => {
    await page.getByRole('button', { name: '다른 상황에서도 해 보기' }).click()
    await expect(page.getByRole('heading', { name: '다른 상황에서는 어떻게 할까요?' })).toBeVisible()
    await page.getByRole('group', { name: '친구에게 다가가는 방법' }).getByRole('button').first().click()
    await expect(page.getByText('손을 흔들어 반갑다고 전했어요.')).toBeVisible()
    await page.getByRole('button', { name: '이야기로 돌아가기' }).click()
    await expect(page.getByRole('heading', { name: '이야기를 마쳤어요' })).toBeVisible()
  })
  await expect(page.getByText('지금까지 모은 스티커 1개')).toBeVisible()
  // Stickers are only shown: a picture, not a button, and not in the Tab order. The next lesson slot stays.
  const board = page.locator('.stamp-board')
  const sticker = board.getByRole('img', { name: `${emotions[topicId].label} 스티커 · ${today()}` })
  await expect(sticker).toBeVisible()
  expect(await sticker.evaluate((el) => el.tagName === 'SPAN' && el.tabIndex < 0)).toBe(true)
  await expect(page.getByText('다음 학습 칸을 누르면 시작해요.')).toBeVisible()
  await expect(board.getByRole('button')).toHaveCount(1)
  await expect(board.getByRole('button', { name: `${emotions[topicIds[1]].label} 학습 시작` })).toBeVisible()

  const session = await readStored(page, STORAGE_KEY)
  expect(session.records).toEqual([{ date: today(), topic: emotions[topicId].label }])
  expect(session.walkId).toBeNull()

  // No server: the guardian menu has no account rows, and nothing left this origin.
  await openGuardian(page)
  await expect(page.getByRole('button', { name: /보호자 계정/ })).toHaveCount(0)
  await expect(page.getByRole('button', { name: /학습 대시보드/ })).toHaveCount(0)
  await page.getByRole('button', { name: /학습 진단 다시 하기/ }).click()
  await page.getByRole('button', { name: '확장', exact: true }).click()
  await expect(page.getByRole('button', { name: '확장', exact: true })).toHaveAttribute('aria-pressed', 'true')
  expect((await readStored(page, STORAGE_KEY)).level).toBe('expand')
  await page.getByRole('button', { name: '뒤로 가기' }).click()

  // Guardian sticker panel: a count line and a grid, shown only (no review buttons).
  await page.getByRole('dialog', { name: '보호자 설정' }).getByRole('button', { name: /스티커판/ }).click()
  const stickers = page.getByRole('dialog', { name: '스티커판' })
  await expect(stickers.locator('.forest-sticker-count')).toHaveText('모은 스티커 1장')
  const [, month, day] = today().split('-').map(Number)
  const cell = stickers.getByRole('list', { name: '모은 스티커' }).getByRole('listitem')
  await expect(cell).toHaveCount(1)
  await expect(cell).toHaveText(`${emotions[topicId].label}${month}월 ${day}일`)
  await expect(stickers.getByRole('button')).toHaveCount(2) // 뒤로 가기, 닫기 only
  await expect(stickers.getByRole('button', { name: '닫기' })).toBeVisible()
  await expect(stickers.getByRole('button', { name: '뒤로 가기' })).toBeVisible()
  await expect(stickers.getByText('스티커를 눌러')).toHaveCount(0)
  expect(requests).toEqual([])
})

test('놀람 학습의 힌트를 복원하고 복습을 칭찬으로 마친다', async ({ page }) => {
  const topicId = 'surprise'
  await prepare(page, { voice: false })
  await seedSession(page, { topicId, step: 0, review: true, activity: {
    practicePhase: 'cue-result', cue: emotions.surprise.practice.target,
  } })
  await page.goto(OFFLINE)
  const click = (name) => page.getByRole('button', { name, exact: true }).click()
  await click('산책 이어가기')
  await click('마음 낱말 고르기')
  await click('또 다른 마음 살펴보기')
  await expect(page.getByText(/두려움일 수 있어요/)).toBeVisible()
  await click('마음 낱말 고르기')
  await click(emotions.surprise.opposite)
  await click('단서 하나 더 보기')
  await page.reload()
  await click('산책 이어가기')
  await expect(page.locator('.edu-quiz-hint')).toContainText(emotions.surprise.clue)
  await click(emotions.surprise.word)
  await click('감정 탐색 마치기')
  await click('다음 학습 시작')
  await mirrorLesson(page, topicId)
  await storyToTalk(page, topicId, 0)
  await replyButton(page, tales.surprise.talk.choices[0]).click()
  await click('동화 놀이 마치기')
  await expect(page.getByText('친구의 반응을 살펴보고 이야기를 나눴어요!')).toBeVisible()
  await click('산책 마치기')
  await expect(page.getByRole('heading', { name: '두들 스티커판' })).toBeVisible()
  expect((await readStored(page, STORAGE_KEY)).records).toEqual([{ date: today(), topic: emotions.surprise.label }])
})
