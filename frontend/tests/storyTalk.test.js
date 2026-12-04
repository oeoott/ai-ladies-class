import assert from 'node:assert/strict'
import test from 'node:test'
import { createApi } from '../src/api.js'
import { emptySession, readSession } from '../src/session.js'
import { forestTales } from '../src/forestTales.js'
import { tales } from '../src/content.js'
import { closestChoice, connectServerTalk, FACES, friendFace, HEARD_DEFAULT, heardLocally, localReply, namedTalk, nextEmote, quotedWords, saidLine, startServerTalk, takeTurn, talkReply, usableTalk, waves } from '../src/storyTalk.js'

const date = '2026-11-22'
const talk = forestTales.joy.talk

function fakeServer(answer) {
  const sent = []
  const api = createApi('http://server', { timeout: 20, send: async (url, options) => {
    sent.push({ url, body: JSON.parse(options.body) })
    // Like fetch, a request that is aborted at the time limit rejects.
    const aborted = new Promise((_, reject) => options.signal.addEventListener('abort', () => reject(new Error('aborted'))))
    const body = await Promise.race([answer(url), aborted])
    return { ok: true, json: async () => body }
  } })
  return { api, sent }
}

test('without a server the talk stays on the built-in script', async () => {
  const turns = new Map()
  const offline = createApi('')
  assert.equal(await startServerTalk(offline, 'w1', turns), null)
  assert.equal(usableTalk({ phase: 'question', talkId: 'c1' }, 'question', false, turns), null)
  const state = { phase: 'reply', ...localReply(0, false) }
  assert.equal(talkReply(state, false, talk.replies), talk.replies[0])
})

test('after a timeout the remaining talk continues on the built-in script', async () => {
  const turns = new Map()
  const { api, sent } = fakeServer((url) => url.endsWith('/talk')
    ? { conversation_id: 'c1', ask: talk.ask, choices: talk.choices }
    : new Promise(() => {}))
  const talkId = await startServerTalk(api, 'w1', turns)
  const question = { phase: 'question', talkId }
  assert.equal(usableTalk(question, 'question', true, turns), 'c1')
  const answer = await takeTurn(api, { talkId, phase: 'question', choice: 1 }, { turns })
  assert.deepEqual(answer.patch, { phase: 'reply', choice: 1, serverReply: null, replyFace: null, talkId: null })
  const reply = { ...question, ...answer.patch }
  assert.equal(talkReply(reply, false, talk.replies), talk.replies[1])
  assert.equal(usableTalk({ ...reply, phase: 'extra' }, 'extra', true, turns), null)
  assert.equal(sent.length, 2)
})

test('a reply that arrives after the scene moved on is ignored', async () => {
  let current = true
  const { api } = fakeServer(async () => {
    current = false
    return { reply: '좋아!', finished: false, fallback_to_picture: false }
  })
  const turns = new Map([['c1', 0]])
  assert.equal(await takeTurn(api, { talkId: 'c1', phase: 'question', choice: 0 }, { isCurrent: () => current, turns }), null)
  assert.equal(turns.get('c1'), 0)
})

test('fallbackToPicture keeps the choices and the conversation', async () => {
  const turns = new Map([['c1', 0]])
  const { api, sent } = fakeServer(async () => ({ reply: '그림으로 골라 볼까요?', finished: false, fallback_to_picture: true }))
  const answer = await takeTurn(api, { talkId: 'c1', phase: 'question', text: '배고파', inputMode: 'voice' }, { turns })
  assert.deepEqual(answer, { patch: null, answered: false, offTopic: false })
  assert.deepEqual(sent[0].body, { choice_index: null, text: '배고파', input_mode: 'voice' })
  assert.equal(usableTalk({ phase: 'question', talkId: 'c1' }, 'question', true, turns), 'c1')
})

test('a server reply is kept after a reload and a reopened question starts a new talk', async () => {
  const turns = new Map([['c1', 0]])
  const { api, sent } = fakeServer(async () => ({ reply: '같이 바람을 타자.', finished: false, fallback_to_picture: false }))
  const answer = await takeTurn(api, { talkId: 'c1', phase: 'question', choice: 0 }, { turns })
  assert.deepEqual(sent[0].body, { choice_index: 0, text: null, input_mode: 'picture' })
  const activity = { step: 2, topic: 'joy', phase: 'question', branch: 0, talkId: 'c1', ...answer.patch }
  const saved = { ...emptySession(date), page: 'lesson', step: 2, walkId: 'w1', activity }
  const restored = readSession(JSON.stringify(saved), date).activity
  assert.equal(talkReply(restored, false, talk.replies), '같이 바람을 타자.')
  assert.equal(usableTalk(restored, 'extra', true, new Map()), 'c1')
  assert.equal(usableTalk({ ...restored, phase: 'question' }, 'question', true, turns), null)
})

test('"내가 한 말" shows the tapped choice, and a spoken sentence only in memory', async () => {
  const reply = { phase: 'reply', ...localReply(1, false) }
  assert.equal(saidLine(reply, 'reply', talk), talk.choices[1]) // 보기를 누르거나 말로 같은 보기를 말함
  const ending = { phase: 'ending', ...localReply(0, true) }
  assert.equal(saidLine(ending, 'ending', talk), talk.extra[0])
  assert.equal(saidLine({ phase: 'question' }, 'question', talk), null)

  // A sentence that got a server reply: the session patch never holds the sentence itself.
  const sentence = '비행기가 멀리 날아갔으면 좋겠어'
  const turns = new Map([['c1', 0]])
  const { api } = fakeServer(async () => ({ reply: '멀리 날아가면 좋겠다.', finished: false, fallback_to_picture: false }))
  const answer = await takeTurn(api, { talkId: 'c1', phase: 'question', text: sentence, inputMode: 'voice' }, { turns })
  assert.equal(JSON.stringify(answer.patch).includes(sentence), false)
  const state = { phase: 'reply', ...answer.patch }
  assert.equal(saidLine(state, 'reply', talk, { phase: 'reply', text: sentence }), sentence) // 이번 방문 메모리
  assert.equal(saidLine(state, 'reply', talk), null) // 새로고침 뒤에는 보이지 않음
  assert.equal(saidLine(state, 'reply', talk, { phase: 'ending', text: sentence }), null) // 다른 장면의 문장은 안 씀
})

test('friend face: listen while choosing, then each line\'s face with nod', async () => {
  const sad = forestTales.sad.talk
  const fallback = 'joy' // the chosen action's expression
  assert.deepEqual(friendFace({}, 'question', sad, fallback), { expression: 'joy', gesture: 'listen' })
  assert.deepEqual(friendFace({}, 'extra', sad, fallback), { expression: 'joy', gesture: 'listen' })
  // script lines (no server): tales.json replyExpressions / endExpressions
  assert.deepEqual(friendFace({ ...localReply(0, false) }, 'reply', sad, fallback), { expression: 'sad', gesture: 'nod' })
  assert.deepEqual(friendFace({ ...localReply(1, true) }, 'ending', sad, fallback), { expression: 'neutral', gesture: 'nod' })
  // a talk without expressions (old data) keeps the action's expression
  assert.equal(friendFace({ ...localReply(0, false) }, 'reply', { replies: ['…'] }, fallback).expression, 'joy')
  assert.equal(friendFace({}, 'consequence', sad, fallback), null)
})

test('friend face: a server reply uses the server expression, unknown or missing falls back', async () => {
  const turns = new Map([['c1', 0]])
  const reply = (expression) => fakeServer(async () => ({ reply: '멀리 날아가면 좋겠다.', finished: false, fallback_to_picture: false, expression }))
  const surprise = await takeTurn(reply('surprise').api, { talkId: 'c1', phase: 'question', text: '비행기', inputMode: 'voice' }, { turns })
  const state = { phase: 'reply', ...surprise.patch }
  assert.deepEqual(friendFace(state, 'reply', talk, 'joy'), { expression: 'surprise', gesture: 'nod' })
  // saved and restored with the session like the reply itself
  const saved = { ...emptySession(date), page: 'lesson', step: 2, walkId: 'w1', activity: { step: 2, topic: 'joy', branch: 0, ...state } }
  assert.equal(friendFace(readSession(JSON.stringify(saved), date).activity, 'reply', talk, 'joy').expression, 'surprise')
  for (const odd of ['excited', null, undefined]) {
    const answer = await takeTurn(reply(odd).api, { talkId: 'c1', phase: 'question', text: '비행기', inputMode: 'voice' }, { turns: new Map([['c1', 0]]) })
    assert.equal(friendFace({ phase: 'reply', ...answer.patch }, 'reply', talk, 'joy').expression, 'joy') // 지금처럼 행동의 표정
  }
})

test('every talk line has one of the drawable faces', () => {
  for (const [id, tale] of Object.entries(forestTales)) {
    assert.equal(tale.talk.replyExpressions.length, tale.talk.replies.length, id)
    assert.equal(tale.talk.endExpressions.length, tale.talk.ends.length, id)
    for (const face of [...tale.talk.replyExpressions, ...tale.talk.endExpressions]) assert.ok(FACES.includes(face), id + ' ' + face)
  }
})

test('{친구} names the friend in the talk questions only, never in what anyone says', () => {
  for (const [id, tale] of Object.entries(forestTales)) {
    for (const line of [...tale.talk.choices, ...tale.talk.replies, ...tale.talk.extra, ...tale.talk.ends]) {
      assert.ok(!line.includes('{친구}'), id + ': ' + line)
    }
    const named = namedTalk(tale.talk, '보리')
    assert.ok(!named.ask.includes('{친구}') && !named.again.includes('{친구}'), id)
    assert.deepEqual(named.replies, tale.talk.replies, id)
  }
  assert.equal(namedTalk({ ask: '{친구}에게 말해요.', again: '또 {친구}와?' }, '라온이').ask, '라온이에게 말해요.')
  assert.equal(namedTalk({ ask: '{친구}에게 말해요.', again: '또 {친구}와?' }, '라온이').again, '또 라온이와?')
})

test('the server talk starts with the forest friend id only', async () => {
  const sent = []
  const api = createApi('http://server', {
    send: async (url, init) => {
      sent.push(JSON.parse(init.body))
      return { ok: true, status: 200, json: async () => ({ conversation_id: 'c9', ask: '', choices: [] }) }
    },
    learner: () => ({ childId: 'kid', token: null }),
  })
  assert.equal(await startServerTalk(api, 'w1', new Map(), 'rabbit'), 'c9')
  assert.equal(await startServerTalk(api, 'w1', new Map()), 'c9')
  assert.deepEqual(sent, [{ character: 'rabbit' }, {}])
})

test('the talk is started with the action chosen on screen, so a late or failed action record does not matter', async () => {
  const sent = []
  const api = createApi('http://server', {
    send: async (url, init) => {
      sent.push([url, JSON.parse(init.body)])
      return { ok: true, status: 200, json: async () => ({ conversation_id: 'c9', ask: '', choices: [] }) }
    },
    learner: () => ({ childId: 'kid', token: null }),
  })
  assert.equal(await startServerTalk(api, 'w1', new Map(), 'bear', 1), 'c9')
  assert.equal(await startServerTalk(api, 'w1', new Map(), undefined, 0), 'c9')
  assert.equal(await startServerTalk(api, 'w1', new Map(), 'lion', null), 'c9') // no action: not sent
  assert.deepEqual(sent.map(([, body]) => body), [
    { character: 'bear', action_index: 1 }, { action_index: 0 }, { character: 'lion' },
  ])
  assert.ok(sent.every(([url]) => url.endsWith('/lessons/story/walks/w1/talk')))
})

test('the friend moves once when the face changes at a result, a reply or the ending, not while it stays', () => {
  const walk = (steps) => steps.reduce((acc, [phase, face, page = null]) => {
    const next = nextEmote(acc.last, phase, face, page)
    if (next && next !== acc.last) acc.moves.push(next.feeling + '@' + phase)
    return { last: next, moves: acc.moves }
  }, { last: null, moves: [] }).moves
  // joy result, the same face while listening and replying: one movement only
  assert.deepEqual(walk([['act', 'joy'], ['consequence', 'joy'], ['question', 'joy'], ['reply', 'joy'], ['extra', 'joy'], ['ending', 'joy']]),
    ['joy@consequence'])
  // the face changes at the reply and at the ending: a movement each time
  assert.deepEqual(walk([['consequence', 'neutral'], ['question', 'neutral'], ['reply', 'surprise'], ['extra', 'surprise'], ['ending', 'joy']]),
    ['neutral@consequence', 'surprise@reply', 'joy@ending'])
  // back to choosing another action: the next result moves again
  assert.deepEqual(walk([['consequence', 'sad'], ['act', 'sad'], ['consequence', 'sad']]), ['sad@consequence', 'sad@consequence'])
  assert.equal(nextEmote(null, 'book', 'joy', 0), null)
  assert.equal(nextEmote(null, 'book', 'joy', 1), null)
  const kept = nextEmote(null, 'consequence', 'anger')
  assert.equal(nextEmote(kept, 'question', 'anger'), kept)
  // 화남: the angry face first shows on page 3 (moves once), stays in 상황 (no repeat); choosing an action clears
  assert.deepEqual(walk([['book', 'neutral', 0], ['book', 'neutral', 1], ['book', 'anger', 2], ['situation', 'anger'],
    ['act', 'anger'], ['consequence', 'neutral']]), ['anger@book', 'neutral@consequence'])
  // opening at 상황 (page 3 skipped, e.g. after a reload): the movement happens there
  assert.deepEqual(walk([['situation', 'anger']]), ['anger@situation'])
})

test('the friend waves only when greeting: each tale\'s first page and 놀람 "작게 손을 흔들자." ending', () => {
  for (const feeling of Object.keys(forestTales)) {
    assert.equal(waves(feeling, 'book', 0), true)
    assert.equal(waves(feeling, 'book', 1), false)
    assert.equal(waves(feeling, 'book', 2), false)
    for (const phase of ['situation', 'act', 'consequence', 'question', 'reply', 'extra']) assert.equal(waves(feeling, phase, 2, 0), false)
  }
  assert.equal(forestTales.surprise.talk.extra[0], '작게 손을 흔들자.')
  assert.equal(waves('surprise', 'ending', 2, 0), true)
  assert.equal(waves('surprise', 'ending', 2, 1), false)
  for (const feeling of ['joy', 'sad', 'anger']) assert.equal(waves(feeling, 'ending', 2, 0), false)
})

test('the friend\'s quoted words in a question go to the speech bubble', () => {
  assert.equal(quotedWords(forestTales.sad.talk.ask), '속상했어.')
  for (const feeling of ['joy', 'surprise', 'anger']) assert.equal(quotedWords(forestTales[feeling].talk.ask), null)
  assert.equal(quotedWords(undefined), null)
})

test('a local first choice is restored before sending a free second sentence', async () => {
  const turns = new Map()
  const calls = []
  const api = {
    startTalk: async () => ({ conversationId: 'restored' }),
    sendTalkTurn: async (id, body) => {
      calls.push({ id, body })
      return { reply: body.text ? '초대장에 별을 그렸어요.' : '좋아!', finished: Boolean(body.text) }
    },
  }
  const id = await connectServerTalk(api, 'walk', { phase: 'extra', choice: 1, inputMode: 'voice', character: 'bear', actionIndex: 0 }, turns)
  assert.equal(turns.get(id), 1)
  const answer = await takeTurn(api, { talkId: id, phase: 'extra', text: '별을 그리자.', inputMode: 'voice' }, { turns })
  assert.equal(answer.answered, true)
  assert.equal(answer.patch.serverEnd, '초대장에 별을 그렸어요.')
  assert.deepEqual(calls, [
    { id, body: { choiceIndex: 1, inputMode: 'voice' } },
    { id, body: { text: '별을 그리자.', inputMode: 'voice' } },
  ])
})

test('reconnection never invents a previous free answer and stops if first-turn restore fails', async () => {
  let starts = 0
  const api = { startTalk: async () => { starts++; return { conversationId: 'new' } },
    sendTalkTurn: async () => null }
  assert.equal(await connectServerTalk(api, 'w', { phase: 'extra', choice: null }), null)
  assert.equal(starts, 0)
  assert.equal(await connectServerTalk(api, 'w', { phase: 'extra', choice: 0 }), null)
  assert.equal(starts, 1)
})

test('the AI’s own off-story judgement is passed on (the screen asks again once)', async () => {
  const { api } = fakeServer(async () => ({ reply: '그림으로 골라 볼까요?', finished: false, fallback_to_picture: true, off_topic: true }))
  const answer = await takeTurn(api, { talkId: 'c1', phase: 'question', text: '바나나 먹고 싶어', inputMode: 'voice' }, { turns: new Map([['c1', 0]]) })
  assert.equal(answer.offTopic, true)
  assert.equal(answer.answered, false)
})

test('without the AI a spoken answer gets the closest choice’s line, or the tale’s default line, and goes on', () => {
  for (const [id, tale] of Object.entries(tales)) {
    const t = tale.talk
    assert.ok(t.heard && t.heard.length <= 30, id + ' has its default line')
    assert.deepEqual(heardLocally(t, t.choices[1] + ' 정말', false), localReply(1, false))
    assert.deepEqual(heardLocally(t, t.extra[0], true), localReply(0, true))
    assert.deepEqual(heardLocally(t, '바나나 먹고 싶어', false), { phase: 'reply', choice: null, serverReply: t.heard, replyFace: null })
    assert.deepEqual(heardLocally(t, '바나나 먹고 싶어', true), { phase: 'ending', extraChoice: null, serverEnd: t.heard, endFace: null })
  }
  assert.equal(closestChoice('같이 놀고 싶어', ['같이 놀자!', '초대장 보내서 기뻐.']), 0)
  assert.equal(closestChoice('놀자', ['놀자 가', '놀자 나']), null) // a tie: no guess
  assert.equal(heardLocally({ choices: ['가'], extra: ['나'] }, '바나나', false).serverReply, HEARD_DEFAULT)
})
