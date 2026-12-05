import { expect, test } from '@playwright/test'
import { OFFLINE } from './ports.js'
import {
  emotionLesson, finishTalk, mirrorLesson, prepare, replyButton, seedSession, storyToTalk, tales,
} from './helpers.js'
import raonAudio from '../src/raon-audio.js'

test('라온이와 함께하는 학습 1·2·3에서 서현 녹음을 재생한다', async ({ page, request }) => {
  const topicId = 'joy'
  const tale = tales[topicId]
  await prepare(page, { observeNarration: true })
  await seedSession(page, { topicId, step: 0 })
  await page.goto(OFFLINE)
  await page.getByRole('button', { name: '산책 이어가기' }).click()

  await emotionLesson(page, topicId, 'basic')
  await mirrorLesson(page, topicId)
  await storyToTalk(page, topicId)
  await replyButton(page, tale.talk.choices[0]).click()
  await finishTalk(page, topicId)

  const { recordings, synthesized } = await page.evaluate(() => window.__narration)
  const raonRecordings = recordings.filter((src) => src.startsWith('/audio/raon/'))
  for (const line of [
    '표정을 살펴보고 마음을 설명하는 말을 찾았어요!',
    '편한 방법으로 표정을 연습하고 마음을 전했어요!',
    '친구의 반응을 살펴보고 이야기를 나눴어요!',
  ]) {
    expect(raonRecordings, line).toContain('/audio/raon/' + raonAudio[line])
  }

  // The app can synthesize tale narration whose recording is missing.
  const narratorLines = new Set([
    ...tale.pages, tale.finalPageReaction, ...tale.actions.map(({ event }) => event), ...tale.talk.ends,
  ].filter(Boolean).map((line) => line.replaceAll('{친구}', '라온이')))
  expect(synthesized.filter((line) => !narratorLines.has(line))).toEqual([])
  for (const path of new Set(raonRecordings)) {
    const response = await request.get(OFFLINE + path)
    expect(response.ok(), path).toBe(true)
    expect(response.headers()['content-type'], path).toContain('audio/')
  }
})
