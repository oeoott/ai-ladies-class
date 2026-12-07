import { emotions } from './content.js'

export const STORAGE_KEY = 'maeum-forest.walk.v1'
// Daily topics in rotation order, from the shared emotions.json.
export const topics = Object.entries(emotions).map(([id, emotion]) => ({ id, label: emotion.label, phrase: emotion.phrase }))
const topicIds = topics.map((topic) => topic.id)
const pages = ['welcome', 'placement', 'ready', 'lesson', 'praise', 'stickers']

export function localDay(now = new Date()) {
  return [
    now.getFullYear(),
    String(now.getMonth() + 1).padStart(2, '0'),
    String(now.getDate()).padStart(2, '0'),
  ].join('-')
}

export function emptySession(day = localDay()) {
  return {
    version: 1,
    day,
    topicId: topicIds[0],
    reviewTopicId: null,
    reviewReturn: null,
    page: 'welcome',
    friendId: 'lion',
    cardPortrait: 'boy',
    friendCharm: null,
    friendHeadwear: null,
    friendNickname: '',
    // 아이 이름 (첫 방문 회원가입 2단계): 라온이가 부르는 이름(childNameForms)과 도장판 제목('…의 도장판')
    childName: '',
    onboarded: false,
    level: 'basic',
    precheckResult: null,
    step: 0,
    placement: null,
    activity: null,
    retestReturn: null,
    walkId: null,
    // 놀이 골라서 다시 하기: { step, back } while one chosen play runs again (back: where it returns to).
    replay: null,
    records: [],
  }
}

function dayValue(day) {
  return /^\d{4}-\d{2}-\d{2}$/.test(day) ? Date.parse(day + 'T00:00:00Z') : NaN
}

function readPrecheckResult(result) {
  if (!Number.isFinite(dayValue(result?.date)) || !Array.isArray(result.levels)
    || result.levels.length !== 3 || !result.levels.every((level) => [1, 2, 3, null].includes(level))) return null
  return { date: result.date, levels: result.levels }
}

// A walk that is already open keeps its date and topic until it finishes.
export function forToday(session, today = localDay()) {
  const difference = Math.round((dayValue(today) - dayValue(session.day)) / 86400000)
  if (!(difference > 0) || session.page !== 'welcome') return session
  const topicId = topicIds[(topicIds.indexOf(session.topicId) + difference) % topics.length]
  return {
    ...session,
    day: today,
    topicId,
    page: 'welcome',
    step: 0,
    placement: null,
    activity: null,
    retestReturn: null,
    walkId: null,
  }
}

export function readSession(raw, today = localDay()) {
  try {
    const saved = JSON.parse(raw)
    if (saved?.version !== 1 || !Number.isFinite(dayValue(saved.day))) return emptySession(today)
    const defaults = emptySession(today)
    const state = {
      ...defaults,
      day: saved.day,
      page: pages.includes(saved.page) ? saved.page : 'welcome',
      topicId: topicIds.includes(saved.topicId) ? saved.topicId : topicIds[0],
      reviewTopicId: ['lesson', 'placement'].includes(saved.page) && topicIds.includes(saved.reviewTopicId)
        ? saved.reviewTopicId : null,
      cardPortrait: saved.cardPortrait === 'girl' ? 'girl' : 'boy',
      friendId: ['lion', 'rabbit', 'bear'].includes(saved.friendId) ? saved.friendId : 'lion',
      friendCharm: ['leaf', 'star', 'flower'].includes(saved.friendCharm)
        ? saved.friendCharm
        : null,
      friendHeadwear: ['sky-hat', 'flower-pin'].includes(saved.friendHeadwear)
        ? saved.friendHeadwear
        : null,
      friendNickname:
        typeof saved.friendNickname === 'string' ? saved.friendNickname.trim().slice(0, 12) : '',
      childName: typeof saved.childName === 'string' ? saved.childName.trim().slice(0, 12) : '',
      onboarded: saved.onboarded === true,
      level: saved.level === 'expand' ? 'expand' : 'basic',
      precheckResult: readPrecheckResult(saved.precheckResult),
      step: [0, 1, 2].includes(saved.step) ? saved.step : 0,
      placement: saved.placement && typeof saved.placement === 'object' ? saved.placement : null,
      activity: saved.activity && typeof saved.activity === 'object' ? saved.activity : null,
      retestReturn: pages.includes(saved.retestReturn) ? saved.retestReturn : null,
      walkId: typeof saved.walkId === 'string' && saved.walkId ? saved.walkId : null,
      records: Array.isArray(saved.records)
        ? saved.records.filter(
            (r) =>
              r && Number.isFinite(dayValue(r.date)) && topics.some((t) => t.label === r.topic),
          )
        : [],
    }
    const replay = saved.replay
    if (state.page === 'lesson' && replay && [0, 1, 2].includes(replay.step) && replay.back && pages.includes(replay.back.page)) {
      const b = replay.back
      state.step = replay.step
      state.replay = {
        step: replay.step,
        topicId: topics.some((t) => t.id === replay.topicId) ? replay.topicId : null,
        back: {
          page: b.page,
          step: [0, 1, 2].includes(b.step) ? b.step : 0,
          activity: b.activity && typeof b.activity === 'object' ? b.activity : null,
          placement: b.placement && typeof b.placement === 'object' ? b.placement : null,
          retestReturn: pages.includes(b.retestReturn) ? b.retestReturn : null,
          walkId: typeof b.walkId === 'string' && b.walkId ? b.walkId : null,
        },
      }
    }
    const back = saved.reviewReturn
    if (state.reviewTopicId && back && pages.includes(back.page)) {
      state.reviewReturn = {
        page: back.page,
        step: [0, 1, 2].includes(back.step) ? back.step : 0,
        activity: back.activity && typeof back.activity === 'object' ? back.activity : null,
        placement: back.placement && typeof back.placement === 'object' ? back.placement : null,
        retestReturn: pages.includes(back.retestReturn) ? back.retestReturn : null,
        walkId: typeof back.walkId === 'string' && back.walkId ? back.walkId : null,
      }
    }
    return forToday(state, today)
  } catch {
    return emptySession(today)
  }
}

// A second tab can be finishing a different, previously opened walk.
export function withRecordedStickers(session, savedRecords) {
  const seen = new Set(session.records.map((record) => record.date))
  const additional = savedRecords.filter((record) => !seen.has(record.date))
  if (!additional.length) return session
  const records = [...session.records, ...additional].sort((a, b) => a.date.localeCompare(b.date))
  return { ...session, records }
}

export function beginWalk(session, today = localDay()) {
  if (['placement', 'ready', 'lesson'].includes(session.page)) return session
  const current = forToday({ ...session, page: 'welcome' }, today)
  if (!current.onboarded) return current
  return {
    ...current,
    page: 'lesson',
    step: 0,
    activity: null,
    placement: null,
    retestReturn: null,
    walkId: null,
  }
}

export function reviewSticker(session, record, fromGuardian = false) {
  const topic = topics.find((item) => item.label === record.topic)
  if (!topic) return session
  const { page, step, activity, placement, retestReturn, walkId } = session
  const reviewReturn = session.reviewReturn || (fromGuardian && !session.reviewTopicId
    ? { page, step, activity, placement, retestReturn, walkId }
    : null)
  return { ...session, page: 'lesson', step: 0, activity: null, placement: null, retestReturn: null, walkId: null, reviewTopicId: topic.id, reviewReturn }
}

export function nextStickerTopic(session) {
  const latest = session.records.reduce((last, record) =>
    !last || record.date >= last.date ? record : last, null)
  if (!latest) return topics.find((topic) => topic.id === session.topicId)
  const index = topics.findIndex((topic) => topic.label === latest.topic)
  return topics[(index + 1) % topics.length]
}

export function startNextStickerLesson(session, today = localDay()) {
  if (session.page !== 'stickers' || !session.onboarded) return session
  const topic = nextStickerTopic(session)
  if (session.records.some((record) => record.date === today)) {
    return reviewSticker(session, { topic: topic.label })
  }
  const current = forToday({ ...session, page: 'welcome', reviewTopicId: null, reviewReturn: null }, today)
  return beginWalk({ ...current, topicId: topic.id }, today)
}

// 놀이 골라서 다시 하기: one play (0 감정 탐색, 1 표정 거울, 2 동화 놀이) with a chosen feeling (topicId; today's
// when not given), from the end screen or the entrance. No sticker; when it ends the screen goes back to where it
// was chosen (finishReplay).
export function startReplay(session, step, topicId = null) {
  if (!session.onboarded || ![0, 1, 2].includes(step)) return session
  const { page, step: was, activity, placement, retestReturn, walkId } = session
  const back = session.replay?.back || { page, step: was, activity, placement, retestReturn, walkId }
  const chosen = topics.some((t) => t.id === topicId) ? topicId : null
  return { ...session, page: 'lesson', step, activity: null, placement: null, retestReturn: null, walkId: null,
    replay: { step, topicId: chosen, back } }
}

// The feeling the lesson shows: a replay's chosen one, else a review's, else today's.
export function lessonTopicId(session) {
  return session.replay?.topicId || session.reviewTopicId || session.topicId
}

export function finishReplay(session) {
  if (!session.replay) return session
  return { ...session, ...session.replay.back, replay: null }
}

export function finishWalk(session) {
  if (session.reviewTopicId) {
    return { ...session, page: 'stickers', step: 2, activity: null, walkId: null, ...session.reviewReturn, reviewTopicId: null, reviewReturn: null }
  }
  const topic = topics.find((entry) => entry.id === session.topicId)
  const records = session.records.some((record) => record.date === session.day)
    ? session.records
    : [...session.records, { date: session.day, topic: topic.label }]
  return { ...session, page: 'praise', records, activity: null, step: 2, walkId: null }
}
