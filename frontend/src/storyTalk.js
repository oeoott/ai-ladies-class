// Story conversation with the server. The built-in script answers whenever the server cannot.

// Turns this tab already sent per conversation, so a scene reopened with the back button starts a new talk.
export const talkTurns = new Map()

export const talkTurn = (phase) => (phase === 'question' ? 0 : 1)

// The server answers only while its conversation is on the same turn as the screen.
export function usableTalk(state, phase, serverTalk, turns = talkTurns) {
  const turn = talkTurn(phase)
  return serverTalk && state.talkId && (turns.get(state.talkId) ?? turn) === turn ? state.talkId : null
}

// The talk questions (ask, again) may name the friend with {친구}, like the tale pages.
// Only the questions: the friend's own lines never contain it, so a server reply and the script agree.
export function namedTalk(talk, name) {
  if (!talk) return talk
  const named = (text) => (typeof text === 'string' ? text.replaceAll('{친구}', name) : text)
  return { ...talk, ask: named(talk.ask), again: named(talk.again) }
}

// character: the forest friend's id (lion, rabbit, bear); the server names the friend from it.
// actionIndex: the action chosen on screen now. Sent with the talk so the friend talks about this result
// even when the separate action record arrived late, out of order or not at all.
export async function startServerTalk(api, walkId, turns = talkTurns, character = undefined, actionIndex = undefined) {
  const talk = await api.startTalk(walkId, {
    ...(character ? { character } : {}),
    ...(Number.isInteger(actionIndex) ? { actionIndex } : {}),
  })
  if (!talk?.conversationId) return null
  turns.set(talk.conversationId, 0)
  return talk.conversationId
}

// A first answer can have stayed local while the server was starting. Before a free second
// sentence, open a conversation and replay only the actual first choice known to this screen.
// Never invent a previous free sentence (it is deliberately not persisted).
export async function connectServerTalk(api, walkId, { phase, choice, inputMode = 'picture', character, actionIndex }, turns = talkTurns) {
  if (phase !== 'question' && (phase !== 'extra' || !Number.isInteger(choice) || choice < 0 || choice > 1)) return null
  const id = await startServerTalk(api, walkId, turns, character, actionIndex)
  if (!id || phase === 'question') return id
  const first = await api.sendTalkTurn(id, { choiceIndex: choice, inputMode })
  if (!first?.reply || first.fallbackToPicture || first.finished) return null
  turns.set(id, 1)
  return id
}

// Without an AI answer: the choice most like what the child said (shared two-letter pieces, ignoring spaces and
// punctuation), or null when neither is close enough or both are equally close.
const plain = (text) => String(text ?? '').normalize('NFKC').replace(/[^\p{L}\p{N}]/gu, '').toLowerCase()
const pairs = (text) => Array.from({ length: Math.max(0, text.length - 1) }, (_, i) => text.slice(i, i + 2))
export function similarity(a, b) {
  const [x, y] = [plain(a), plain(b)]
  if (!x || !y) return 0
  if (x === y) return 1
  const left = pairs(x)
  const right = pairs(y)
  if (!left.length || !right.length) return 0
  const pool = [...right]
  let shared = 0
  for (const pair of left) {
    const at = pool.indexOf(pair)
    if (at >= 0) { shared += 1; pool.splice(at, 1) }
  }
  return (2 * shared) / (left.length + right.length)
}
export const CLOSE_ENOUGH = 0.4
export function closestChoice(text, choices = []) {
  const scores = choices.map((choice) => similarity(text, choice))
  const best = Math.max(0, ...scores)
  if (best < CLOSE_ENOUGH || scores.filter((score) => score === best).length > 1) return null
  return scores.indexOf(best)
}
export const HEARD_DEFAULT = '말해 줘서 고마워.'

// A spoken answer the friend answers without the AI (no server, no key, a failed call, or the second answer
// after asking again): the closest choice's script line, otherwise the tale's own default line (talk.heard).
// The talk always goes on; the child who spoke is never sent to the choices.
export function heardLocally(talk, text, isExtra) {
  const index = closestChoice(text, isExtra ? talk?.extra : talk?.choices)
  if (index != null) return localReply(index, isExtra)
  const line = talk?.heard || HEARD_DEFAULT
  return isExtra
    ? { phase: 'ending', extraChoice: null, serverEnd: line, endFace: null }
    : { phase: 'reply', choice: null, serverReply: line, replyFace: null }
}

export function localReply(choice, isExtra) {
  return isExtra
    ? { phase: 'ending', extraChoice: choice, serverEnd: null, endFace: null }
    : { phase: 'reply', choice, serverReply: null, replyFace: null }
}

// Friend faces PaintedFriend can draw. Talk lines and server replies may only use these.
export const FACES = ['joy', 'surprise', 'sad', 'anger', 'neutral', 'fear', 'disgust']

// Friend's face and pose in the talk scenes (existing faces and gestures only, no new animation):
// - question / extra (the child is choosing or speaking): listen
// - reply and ending: the line's expression and nod (the mouth moves while the line is read aloud)
// A server reply uses the expression the server sent; a script line uses tales.json replyExpressions /
// endExpressions. Without one it stays `fallback` (the chosen action's expression), as before.
export function friendFace(state, phase, talk, fallback) {
  if (phase === 'question' || phase === 'extra') return { expression: fallback, gesture: 'listen' }
  if (phase !== 'reply' && phase !== 'ending') return null
  const ending = phase === 'ending'
  const fromServer = ending ? state.serverEnd : state.serverReply
  const line = fromServer
    ? (ending ? state.endFace : state.replyFace)
    : talk?.[ending ? 'endExpressions' : 'replyExpressions']?.[ending ? state.extraChoice : state.choice]
  return { expression: FACES.includes(line) ? line : fallback, gesture: 'nod' }
}

// The friend waves (the 'speak' gesture moves the raised paw) only when greeting: the first page of every
// tale, and the endings where the friend waves hello (GREETING_ENDS: tale → extra choice indexes).
// Every other scene keeps the paw still and uses listen or nod.
export const GREETING_ENDS = { surprise: [0] } // 놀람 "작게 손을 흔들자."

export function waves(feeling, phase, page, extraChoice) {
  if (phase === 'book') return page === 0
  return phase === 'ending' && (GREETING_ENDS[feeling] || []).includes(extraChoice)
}

// The friend's own words in a talk question ("친구가 “속상했어.” 하고 말해요." → "속상했어."), shown in the
// speech bubble too. null when the question quotes nothing.
export function quotedWords(text) {
  return typeof text === 'string' ? (text.match(/“([^”]+)”/)?.[1] ?? null) : null
}

export function talkReply(state, isEnding, lines) {
  const server = isEnding ? state.serverEnd : state.serverReply
  return server || lines[isEnding ? state.extraChoice : state.choice]
}

// "내가 한 말" above the friend's reply: the sentence said aloud in this visit (`spoken`, kept in memory
// only), otherwise the choice that was tapped or recognised. null hides the line.
export function saidLine(state, phase, conversation, spoken = null) {
  if (phase !== 'reply' && phase !== 'ending') return null
  if (spoken?.phase === phase) return spoken.text
  const line = phase === 'reply' ? conversation.choices?.[state.choice] : conversation.extra?.[state.extraChoice]
  return line ?? null
}

// Resolves to null when the scene moved on while waiting. Otherwise `patch` updates the lesson
// (null keeps it) and `answered` tells whether the child's words got a reply.
export async function takeTurn(api, { talkId, phase, choice = null, text = null, inputMode = 'picture' },
  { isCurrent = () => true, turns = talkTurns } = {}) {
  const isExtra = phase === 'extra'
  const result = await api.sendTalkTurn(talkId, text ? { text, inputMode } : { choiceIndex: choice, inputMode })
  if (!isCurrent()) return null
  if (result?.reply && !result.fallbackToPicture) {
    turns.set(talkId, talkTurn(phase) + 1)
    const face = FACES.includes(result.expression) ? result.expression : null
    return {
      patch: { ...localReply(choice, isExtra), [isExtra ? 'serverEnd' : 'serverReply']: result.reply, [isExtra ? 'endFace' : 'replyFace']: face },
      answered: true,
    }
  }
  // Without an answer the server may still have taken the turn, so the rest of the talk stays local.
  const talk = { talkId: result ? talkId : null }
  // offTopic: the AI itself judged the words off the story (the screen asks again, once).
  if (text) return { patch: result ? null : talk, answered: false, offTopic: Boolean(result?.offTopic) }
  return { patch: { ...localReply(choice, isExtra), ...talk }, answered: true }
}

// Whole-body feeling movement of the friend in the tale (PaintedFriend `emote`). It plays once when the face
// changes at the tale's third page (bookPage 2, where the feeling happens) or the scene after it, an action's
// result, the friend's reply or the ending, and not again while the face stays the same (the listening
// scenes in between keep it). Pages 1-2 and choosing an action clear it, so the next result moves again.
// Returns { feeling, phase, key } or null; PaintedFriend does not move for 'neutral'.
export const EMOTE_PHASES = ['situation', 'consequence', 'reply', 'ending']
export function nextEmote(previous, phase, expression, bookPage = null) {
  const moves = EMOTE_PHASES.includes(phase) || (phase === 'book' && bookPage === 2)
  if (!moves) return phase === 'question' || phase === 'extra' ? previous : null
  if (previous?.feeling === expression) return previous
  return { feeling: expression, phase, key: phase + '-' + expression }
}
