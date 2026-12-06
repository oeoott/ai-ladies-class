import { narrate, NarrationActive, NarrationVoice, setSpeechProvider, useNarration } from './narration.js'
import { createAzureSpeech } from './azureSpeech.js'
import { setAzureSpeech } from './speechEngine.js'
import { readSpeechSetting, saveSpeechSetting } from './speechSettings.js'
import { flushConsent, holdConsent, pendingConsent } from './signupConsent.js'
import React, { useCallback, useEffect, useRef, useState } from 'react'
import { ArrowLeft, Pause, PawPrint, Play, ShieldCheck, Sprout } from 'lucide-react'
import { ForestEntrance } from './ForestEntrance.jsx'
import { GuidePortrait } from './PaintedFriend.jsx'
import { JourneyProgress } from './JourneyProgress.jsx'
import { CardPortrait, LevelTest, Lesson } from './Activities.jsx'
import { Panel } from './Panels.jsx'
import { LearningPrecheck } from './LearningPrecheck.jsx'
import { JOY_PRAISE } from './JoyBlockTale.jsx'
import { api, onRefused, setLearner } from './api.js'
import { MediaAccess, mediaAccess } from './mediaAccess.js'
import { taleBackground } from './taleBackgrounds.js'
import {
  childNickname,
  choseProfile,
  createLinkGate,
  deviceId,
  expired,
  learnerFor,
  linkedDevice,
  loadGuardian,
  needsConsent,
  readConsent,
  needsLink,
  saveGuardian,
  signOutDevice,
  signedIn,
} from './guardian.js'
import {
  STORAGE_KEY,
  beginWalk,
  emptySession,
  finishWalk,
  finishReplay,
  lessonTopicId,
  forToday,
  readSession,
  nextStickerTopic,
  startNextStickerLesson,
  topics,
  withRecordedStickers,
} from './session.js'

const asset = (file) => import.meta.env.BASE_URL + file
const recipientKey = 'maeum-forest.report-recipient.v1'
const resumePrompt = '그러면 이제 다시 이어가 볼까요?'
const friends = [
  { id: 'lion', name: '라온', familiar: '라온이', species: '사자' },
  { id: 'rabbit', name: '보리', familiar: '보리', species: '토끼' },
  { id: 'bear', name: '두리', familiar: '두리', species: '곰' },
].map((friend) => ({
  ...friend,
  image: asset('art/' + friend.id + '.webp'),
  walkImage: asset('art/' + friend.id + '-walk.webp'),
}))

const friendName = (id) => (friends.find((f) => f.id === id) || friends[0]).name

function startSession() {
  try {
    const saved = readSession(localStorage.getItem(STORAGE_KEY))
    if (saved.page === 'praise' || saved.page === 'stickers') {
      return forToday({ ...saved, page: 'welcome' })
    }
    return saved
  } catch {
    return emptySession()
  }
}

function SceneTools({ onGuard, onRest, learning, resting }) {
  return (
    <div className="scene-tools">
      {learning && (
        <button type="button" className="scene-tool" onClick={onRest} aria-haspopup="dialog">
          {resting ? <Play aria-hidden="true" /> : <Pause aria-hidden="true" />}
          {resting ? '쉬는 중' : '쉬어 가기'}
        </button>
      )}
      <button
        type="button"
        className="scene-tool guardian-button"
        onClick={onGuard}
        aria-label="보호자"
        title="보호자 설정"
        aria-haspopup="dialog"
      >
        <ShieldCheck aria-hidden="true" />
      </button>
    </div>
  )
}

// Collected stickers are only shown (a picture, not a button). The first empty slot still starts the next lesson.
// fresh: today's new stamp. Its slot starts empty and the stamp comes down onto it when the board opens
// (styles.css .stamp-landing; shown at once when motion is reduced).
function Stamp({ record, nextTopic, onNext, fresh = false }) {
  if (!record && nextTopic) {
    return (
      <button type="button" className="stamp stamp-next" onClick={onNext} aria-label={nextTopic.label + ' 산책 시작'}>
        <span>{nextTopic.label}</span>
        <span className="stamp-next-label">다음 산책</span>
      </button>
    )
  }
  if (!record) {
    return <span className="stamp" aria-hidden="true"><PawPrint /></span>
  }
  const label = record.topic + ' 도장 · ' + record.date
  const stamp = (
    <span className="stamp filled" role={fresh ? undefined : 'img'} aria-label={fresh ? undefined : label} aria-hidden={fresh || undefined}>
      <Sprout aria-hidden="true" />
      <span aria-hidden="true">{record.topic}</span>
    </span>
  )
  return fresh ? <span className="stamp stamp-landing" role="img" aria-label={label}>{stamp}</span> : stamp
}

function LessonReady({ friend, level, onStart }) {
  useNarration('준비가 끝났어요. 이제 첫 번째 놀이를 시작해요.')
  return (
    <section className="praise-clearing">
      <div className="praise-note lesson-ready-note">
        <h1>준비 놀이를 마쳤어요</h1>
        <p>{level === 'expand' ? '비슷한 마음 낱말도 함께 찾아봐요.' : '두 가지 마음 낱말 중 하나를 골라 봐요.'}</p>
      </div>
      <GuidePortrait className="reward-friend" friend={friend} />
      <button type="button" className="primary" onClick={onStart}>
        <span className="lesson-start-label">학습 시작하기</span>
      </button>
    </section>
  )
}

function Reward({ page, friend, records, onBook, onFinish, nextTopic, onNext, praiseLine, today, childName }) {
  const completionTitle = '동화 놀이를 마쳤어요'
  // praiseLine: a tale's own closing line (기쁨 블록 성: JOY_PRAISE).
  const praise = praiseLine || '친구의 반응을 살펴보고 이야기를 나눴어요!'
  const bookLine = nextTopic ? '다음 칸을 누르면 시작해요.' : '지금까지 모은 스티커예요.'
  // 도장판에서는 읽지 않는다.
  useNarration(page === 'stickers' ? '' : praise)
  const title = useRef(null)
  useEffect(() => {
    title.current?.focus({ preventScroll: true })
  }, [page])
  const isBook = page === 'stickers'
  const lastSheet = Math.max(0, Math.ceil((records.length + Number(Boolean(nextTopic))) / 5) - 1)
  const [sheet, setSheet] = useState(lastSheet)
  const pageStart = sheet * 5
  const group = records.slice(pageStart, pageStart + 5)
  return (
    <section className={isBook ? 'sticker-book' : 'praise-clearing'}>
      {isBook ? (
        <>
          <h1 ref={title} tabIndex="-1">
            {childName ? childName + '의 도장판' : '나의 도장판'}
          </h1>
          <p>{bookLine}</p>
          <div className="stamp-board">
            {Array.from({ length: 5 }, (_, i) => (
              <Stamp key={i} record={group[i]}
                fresh={pageStart + i === records.length - 1 && group[i]?.date === today}
                nextTopic={pageStart + i === records.length ? nextTopic : null} onNext={onNext} />
            ))}
          </div>
          {lastSheet > 0 && (
            <div className="stamp-pages">
              <button type="button" disabled={!sheet} onClick={() => setSheet(sheet - 1)}>이전 장</button>
              <span aria-live="polite">{sheet + 1} / {lastSheet + 1}</span>
              <button type="button" disabled={sheet === lastSheet} onClick={() => setSheet(sheet + 1)}>다음 장</button>
            </div>
          )}
          {/* 산책 마치기, 그 오른쪽에 더 산책하기(다음 칸을 누른 것과 같음; 다음 칸이 없으면 숨김). 같은 높이. */}
          <div className="praise-actions">
            <button type="button" className="primary" onClick={onFinish}>
              산책 마치기
            </button>
            {nextTopic && <button type="button" className="edu-secondary" onClick={onNext}>더 산책하기</button>}
          </div>
        </>
      ) : (
        <>
          <div className="praise-note">
            <h1 ref={title} tabIndex="-1">
              {completionTitle}
            </h1>
            <p>{praise}</p>
          </div>
          <GuidePortrait className="reward-friend" friend={friend} />
          {/* The sticker just earned, centred above the two buttons (one row, the same size). */}
          {records.length > 0 && (
            <div className="praise-sticker"><Stamp record={records[records.length - 1]} /></div>
          )}
          <div className="praise-actions">
            <button type="button" className="primary" onClick={onFinish}>산책 마치기</button>
            <button type="button" className="edu-secondary" onClick={onBook}>도장판 보기</button>
          </div>
        </>
      )}
    </section>
  )
}


// Where ← goes from each guardian sub-screen (the settings, or the screen it was opened from).
const BACK = {
  dashboard: 'guardian', report: 'guardian', records: 'guardian', retest: 'guardian', friends: 'guardian',
  portrait: 'guardian', guardianAccount: 'guardian', login: 'guardian', signupAccount: 'guardian',
  forgotPassword: 'login', verifyEmail: 'login', account: 'report',
  privacy: 'guardian', consentHistory: 'privacy', withdraw: 'privacy',
  speech: 'guardian',
}
// Where ← goes in the first visit: one step back. The first screen (보호자 로그인) has no step before it.
// 'signup' goes back to the screen it came from ('together' or 'bringParent'), set in App.
const ONBOARDING_BACK = {
  bringParent: 'together', portrait: 'gate', chooseFriend: 'portrait', friendHello: 'chooseFriend',
  signupAccount: 'login', forgotPassword: 'login', verifyEmail: 'login',
}
function App() {
  const [session, setSession] = useState(startSession)
  const [hasEntered, setHasEntered] = useState(false)
  const [panel, setPanel] = useState(null)
  const [resuming, setResuming] = useState(false)
  useEffect(() => {
    if (!resuming) return
    // Play the return cue after the scene's narration effect has resumed.
    narrate(resumePrompt, { recording: asset('audio/raon/resume-walk.mp3') })
    const timer = setTimeout(() => setResuming(false), 4200)
    return () => clearTimeout(timer)
  }, [resuming])
  const [storageUnavailable, setStorageUnavailable] = useState(false)
  const [recipient, setRecipient] = useState(() => {
    try {
      return sessionStorage.getItem(recipientKey) || ''
    } catch {
      return ''
    }
  })
  // Guardian account (only with a server). Learning requests read it through setLearner below.
  const [guardian, setGuardianState] = useState(loadGuardian)
  const rememberGuardian = useRef(true)
  const signupChildName = useRef('')
  // 첫 방문 회원가입 단계 다음에 나오는 보호자 비밀번호 창이면 true (단계 점 4/4). 계정 없이 시작하기에서는 false.
  const [signupGate, setSignupGate] = useState(false)
  const guardianRef = useRef(guardian)
  const [linkNote, setLinkNote] = useState('')
  // 음성 기능: the guardian's choice on this device and whether the server has Azure Speech.
  // Azure is used only when both are true; otherwise the on-device recognition and browser voice, as before.
  const [speech, setSpeech] = useState(() => readSpeechSetting())
  const [speechServer, setSpeechServer] = useState(false)
  useEffect(() => {
    let live = true
    api.speechStatus?.().then((status) => { if (live) setSpeechServer(Boolean(status?.available)) })
    return () => { live = false }
  }, [])
  // Reading aloud uses Azure whenever the server has it (only the app's own sentences go out), so lines without a
  // recording are read in the friend's / narrator's voice (voices.json). Listening uses Azure only when the
  // guardian chose it (the child's voice goes to Azure); otherwise on-device recognition.
  useEffect(() => {
    const engine = speechServer ? createAzureSpeech({ getToken: () => api.speechToken(deviceId()) }) : null
    setAzureSpeech(engine && speech.provider === 'azure' ? engine : null)
    setSpeechProvider(engine && { speak: engine.speak, stopSpeaking: engine.stopSpeaking })
    return () => engine?.cancelListening()
  }, [speech, speechServer])
  const setGuardian = useCallback((update) => {
    const next = typeof update === 'function' ? update(guardianRef.current) : update
    guardianRef.current = next
    saveGuardian(next, rememberGuardian.current)
    setGuardianState(next)
  }, [])
  useEffect(() => {
    setLearner(() => linkGate.current.learner())
    // Nothing on the child's screen: the settings say it to the guardian (Panels.jsx).
    onRefused((code, token) => {
      if (code === 'LOGIN_REQUIRED' && !guardianRef.current.token && !guardianRef.current.loginNeeded) {
        setGuardian((g) => ({ ...g, loginNeeded: true }))
      }
      // The saved sign-in no longer works on the server: forget it, as the guardian screens do on 401.
      if (code === 'LOGIN_EXPIRED' && token && guardianRef.current.token === token) setGuardian(expired)
    })
  }, [setGuardian])
  const entry = useRef('welcome')
  const signupDraft = useRef(null)
  const history = useRef([])
  const [showPrecheck, setShowPrecheck] = useState(false)
  const { page } = session
  const baseFriend = friends.find((f) => f.id === session.friendId) || friends[0]
  const name = session.friendNickname || baseFriend.name
  const last = name.charCodeAt(name.length - 1) - 0xac00
  const familiar = last >= 0 && last < 11172 && last % 28 !== 0 ? name + '이' : name
  const friend = {
    ...baseFriend,
    name,
    familiar,
    charm: session.friendCharm,
    headwear: session.friendHeadwear,
    nickname: session.friendNickname,
  }
  const topic = topics.find((t) => t.id === lessonTopicId(session)) || topics[0]
  const showEntrance = !hasEntered || page === 'welcome'
  const learning = !showEntrance && (page === 'lesson' || page === 'placement')
  const inTale = page === 'lesson' && session.step === 2
  // Lesson 3: the tale's one background picture for every scene (taleBackgrounds.js).
  // 기쁨 블록 성: its end screen (praise) keeps the tale's room picture.
  const landscape = inTale || (page === 'praise' && topic.id === 'joy') ? taleBackground(topic.id) : 'art/forest-gate.webp'
  const finished = session.records.some((r) => r.date === session.day)
  // 도장판 제목의 아이 이름: 보호자 가입 때 정한 아이 프로필 이름. 이름 없이 만든 프로필은 숲 친구 이름이라 쓰지 않는다.
  // 첫 방문 회원가입에서 정한 이름(session.childName)이 먼저: 라온이가 부르는 이름(Lesson progress.childName)과 같은 값.
  const childName = session.childName || (guardian.profileName && guardian.profileName !== baseFriend.name
    && guardian.profileName !== session.friendNickname ? guardian.profileName : '')
  const patch = useCallback((values) => setSession((current) => ({ ...current, ...values })), [])
  const sessionRef = useRef(session)
  sessionRef.current = session
  useEffect(() => {
    try {
      const stored = localStorage.getItem(STORAGE_KEY)
      const merged = stored ? withRecordedStickers(session, readSession(stored).records) : session
      if (merged !== session) {
        setSession(merged)
        return
      }
      const serialized = JSON.stringify(session)
      if (stored !== serialized) localStorage.setItem(STORAGE_KEY, serialized)
    } catch {
      setStorageUnavailable(true)
    }
  }, [session])

  useEffect(() => {
    const refreshDay = () => setSession((current) => forToday(current))
    const onVisible = () => {
      if (!document.hidden) refreshDay()
    }
    document.addEventListener('visibilitychange', onVisible)
    const timer = window.setInterval(refreshDay, 60000)
    return () => {
      document.removeEventListener('visibilitychange', onVisible)
      clearInterval(timer)
    }
  }, [])
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [page, session.step, showEntrance])

  // A memory-backed development server can restart while this tab retains its walk/talk ids.
  // Check once per saved walk; only 404 clears server ids. Keep local learning progress and stickers.
  useEffect(() => {
    if (page !== 'lesson' || !session.walkId || !api.enabled) return
    const savedId = session.walkId
    let live = true
    api.getWalk(savedId).then((result) => {
      if (!live || result.status !== 404) return
      setSession((current) => {
        if (current.page !== 'lesson' || current.walkId !== savedId) return current
        const activity = current.activity ? { ...current.activity, talkId: null } : null
        if (current.step === 2 && activity && ['question', 'reply', 'extra', 'ending'].includes(activity.phase)) {
          // A new server conversation must start at turn 0, even if the screen was on the second turn.
          Object.assign(activity, { phase: 'question', choice: null, extraChoice: null,
            serverReply: null, serverEnd: null, replyFace: null, endFace: null })
        }
        return { ...current, walkId: null, activity }
      })
    })
    return () => { live = false }
  }, [page, session.walkId])

  // The walk is recorded on the server when available; the lesson never waits for it.
  const pendingWalk = useRef(null)
  // A replayed play (놀이 골라서 다시 하기) is its own walk, marked replay with its play.
  const keyOf = (s) => [s.day, lessonTopicId(s), s.level, Boolean(s.reviewTopicId), s.replay ? s.replay.step : ''].join('|')
  // Back on today's 동화 놀이 끝 화면 from the stamp board: that walk is over, no new one.
  const walkOver = session.step === 2 && session.activity?.completed && session.records.some((r) => r.date === session.day)
  const walkKey = page === 'lesson' && !session.walkId && !walkOver ? keyOf(session) : null
  useEffect(() => {
    if (!walkKey || !api.enabled || pendingWalk.current === walkKey) return
    pendingWalk.current = walkKey
    const [day, topicId, level, review, replayStep] = walkKey.split('|')
    api.startWalk({ topicId, level, day, review: review === 'true', replayStep: replayStep === '' ? null : Number(replayStep) }).then((walk) => {
      if (pendingWalk.current === walkKey) pendingWalk.current = null
      if (!walk?.id) return
      setSession((current) => current.page === 'lesson' && !current.walkId && keyOf(current) === walkKey
        ? { ...current, walkId: walk.id }
        : current)
    })
  }, [walkKey])
  // 기쁨 블록 성 동화 ends on its own sticker screen: 산책 마치기 → the entrance, 스티커판 보기 → the sticker board.
  // A replay never goes back into the tale it was picked from (that tale's talk would carry on).
  function endJoyTale(next) {
    history.current = []
    setResuming(false)
    if (session.walkId) api.completeWalk(session.walkId)
    setSession((current) => {
      const done = current.replay ? finishReplay(current) : finishWalk(current)
      return next === 'stickers' ? { ...done, page: 'stickers' } : forToday({ ...done, page: 'welcome' })
    })
  }
  function endReplay() {
    history.current = []
    if (session.walkId) api.completeWalk(session.walkId)
    setSession(finishReplay)
  }

  function move(values) {
    setResuming(false)
    const { page, placement, step, activity, retestReturn, onboarded, level } = session
    const phaseChanged = ['practicePhase', 'mirrorPhase', 'phase', 'bookPage', 'showBookReaction', 'completed', 'transfer', 'transferChoice']
      .some((field) => activity?.[field] !== values.activity?.[field])
    if ((values.page && values.page !== page) || ('step' in values && step !== values.step)
      || ('activity' in values && (phaseChanged || values.activity === null))
      || ('placement' in values && ['index', 'introduced', 'showExample', 'choice']
        .some((field) => placement?.[field] !== values.placement?.[field]))) {
      history.current.push({ page, placement, step, activity, retestReturn, onboarded, level })
    }
    patch(values)
  }
  function previousScene() {
    setResuming(false)
    const previous = history.current.pop()
    if (previous) {
      const keepHint = page === 'placement' && previous.page === 'placement' && session.placement?.usedHint
      patch(keepHint ? { ...previous, placement: { ...previous.placement, usedHint: true } } : previous)
      return
    }
    if (page === 'placement' && session.retestReturn) {
      patch({ page: session.retestReturn, placement: null, retestReturn: null })
      return
    }
    if (page === 'placement' && !session.onboarded) {
      patch({ page: 'welcome', placement: null })
      open('friendHello', 'onboarding')
      return
    }
    setHasEntered(false)
  }
  function retest() {
    history.current = []
    const returnPage = page === 'placement' ? session.retestReturn : session.onboarded ? page : null
    patch({ page: 'placement', placement: null, retestReturn: returnPage })
    setPanel(null)
  }
  function open(mode, origin) {
    setResuming(false)
    entry.current = origin
    setPanel(mode)
  }
  function enterForest() {
    history.current = []
    setHasEntered(true)
    const next = beginWalk(session)
    setSession(next)
    if (next.page === 'welcome') open('login', 'onboarding')
    if (next.page === 'placement' && !next.onboarded) setShowPrecheck(true)
  }
  function finishPrecheck(appearance) {
    history.current = []
    patch({ ...appearance, onboarded: true, page: 'lesson', step: 0, activity: null, placement: null, retestReturn: null })
    setShowPrecheck(false)
    followFriend(appearance.friendId, appearance.friendNickname)
  }
  function saveRecipient(email) {
    setRecipient(email)
    try {
      if (email) sessionStorage.setItem(recipientKey, email)
      else sessionStorage.removeItem(recipientKey)
    } catch {
      // The address still works for the current visit when tab storage is unavailable.
    }
  }
  function completeAccount(email) {
    saveRecipient(email)
    setSignupGate(false)
    setPanel(entry.current === 'onboarding' ? 'gate' : 'report')
  }
  // Signed in: the child profile follows the forest friend and its name (sent, not awaited).
  // Without a server, or if it fails, the change stays on this device as before.
  function followFriend(id, nickname) {
    const g = guardianRef.current
    if (g.token && g.profileId) {
      const childName = childNickname(nickname, friendName(id))
      api.updateChild(g.token, g.profileId, { nickname: childName, character: id })
      setGuardian((current) => ({ ...current, profileName: childName }))
    }
  }
  function chooseFriend(id, { charm, headwear, nickname }) {
    const appearance = {
      friendId: id,
      friendCharm: charm,
      friendHeadwear: headwear,
      friendNickname: nickname,
    }
    patch(appearance)
    setPanel('guardian')
    followFriend(id, nickname)
  }
  function chooseFirstFriend(id) {
    patch({ friendId: id, friendCharm: null, friendHeadwear: null, friendNickname: '' })
    setPanel('friendHello')
    followFriend(id, '')
  }
  function startPlacement() {
    patch({ page: 'placement', placement: null })
    setPanel(null)
  }
  function afterTest(level, answers) {
    if (answers?.length) api.savePlacement({ answers, level }) // 보내기만 하고 기다리지 않는다
    move({
      onboarded: true,
      level,
      page: session.retestReturn || 'ready',
      placement: null,
      retestReturn: null,
    })
  }
  // The first time a profile is chosen on this device, move the device records to it (retried until it works).
  // The link note is shown only while the guardian account panel is open, right after linking.
  // Leaving the panel clears it, so reopening the panel does not show an old note.
  const panelRef = useRef(panel)
  panelRef.current = panel
  const showLinkNote = useCallback((text) => {
    setLinkNote(panelRef.current === 'guardianAccount' ? text : '')
  }, [])
  useEffect(() => {
    if (panel !== 'guardianAccount') setLinkNote('')
  }, [panel])

  // Learning, walk and talk requests made while linking wait in the gate; the screen does not.
  const linkGate = useRef(null)
  linkGate.current ??= createLinkGate(() => learnerFor(guardianRef.current, deviceId()))
  const linkThisDevice = useCallback(() => {
    const gate = linkGate.current
    const current = guardianRef.current
    const device = deviceId()
    if (gate.linking || !needsLink(current, device)) return
    gate.start()
    showLinkNote('이 기기의 기록을 ' + current.profileName + ' 프로필로 옮기고 있어요.')
    api.linkDevice(current.token, current.profileId, device).then((result) => {
      if (result.data || result.status === 409) {
        // The device id is tied to a profile now (409: already tied), so it is not used again either way.
        setGuardian((g) => linkedDevice(g, device))
        showLinkNote(result.data ? '이 기기의 기록을 ' + current.profileName + ' 프로필로 옮겼어요.' : '')
      } else if (result.status === 401 && guardianRef.current.token === current.token) {
        showLinkNote('')
        setGuardian(expired)
      } else {
        showLinkNote('기록 옮기기는 다음에 다시 할게요.')
      }
      gate.finish() // waiting requests go out now: profile id and token, or the device id if linking failed
    })
  }, [setGuardian, showLinkNote])
  useEffect(() => {
    if (api.enabled) linkThisDevice()
  }, [linkThisDevice])

  // One account has one child. After sign-up or sign-in, use that child (or make it from this device's
  // forest friend and its name), then link this device's records to it. Retried on the next start if it fails.
  const settling = useRef(false)
  const settleChild = useCallback(async () => {
    const g = guardianRef.current
    if (!api.enabled || !g.token || g.profileId || settling.current) return
    settling.current = true
    try {
      const listed = await api.listChildren(g.token)
      if (listed.status === 401) {
        setGuardian(expired)
        return
      }
      if (!listed.data) return
      let child = listed.data[0] || null
      if (child) {
        // Another device made this child: show the same forest friend here.
        const base = friends.find((f) => f.id === child.character) || friends[0]
        patch({ friendId: base.id, friendNickname: child.nickname === base.name ? '' : child.nickname })
      } else {
        const current = sessionRef.current
        const made = await api.createChild(g.token, {
          nickname: childNickname(signupChildName.current || current.friendNickname, friendName(current.friendId)),
          character: friends.some((f) => f.id === current.friendId) ? current.friendId : friends[0].id,
        })
        child = made.data || (made.status === 409 ? (await api.listChildren(g.token)).data?.[0] : null) || null
      }
      if (!child || guardianRef.current.token !== g.token) return
      signupChildName.current = ''
      setGuardian((current) => choseProfile(current, child))
      linkThisDevice()
    } finally {
      settling.current = false
    }
  }, [linkThisDevice, patch, setGuardian])
  useEffect(() => {
    settleChild()
  }, [settleChild])
  // Sign-out and account deletion both forget the account and start a new device id.
  // After deletion the panel stays open to show that it worked.
  function forgetAccount() {
    signOutDevice()
    guardianRef.current = loadGuardian()
    setGuardianState(guardianRef.current)
    setLinkNote('')
  }
  function signOut() {
    forgetAccount()
    setPanel('guardian')
  }
  const onExpired = useCallback(() => {
    setGuardian(expired)
    setPanel('login')
  }, [setGuardian])

  // X closes the whole menu; ← (guardian menu only) goes back one screen, to the settings or the screen before.
  function closePanel() {
    if (panel === 'rest') {
      setResuming(true)
    }
    setPanel(null)
  }
  // The first visit has ← too, one step back (ONBOARDING_BACK); 'signup' returns to where it was opened from.
  const signupFrom = useRef('login')
  function openPanel(mode) {
    if (mode === 'signup') signupFrom.current = panel
    setPanel(mode)
  }
  const backTo = entry.current === 'guardian' ? BACK[panel]
    : entry.current === 'onboarding' ? (
      panel === 'signup' ? signupFrom.current
        : panel === 'gate' ? (guardian.token ? 'login' : 'signup')
          : ONBOARDING_BACK[panel]
    )
    : undefined
  // On the first visit the account email also fills the report address.
  function signInFirstVisit(account) {
    if (account.email) saveRecipient(account.email)
    signupChildName.current = account.childName || ''
    if (account.childName) patch({ childName: account.childName.trim().slice(0, 12) })
    // 가입 동의: 저장될 때까지 기기에 들고 있다가 저장한다(saveHeldConsent). 음성 인식 동의는 '음성 기능'과 같은 값.
    if (account.consent) {
      holdConsent(account.consent)
      const azure = account.consent.azure_speech === true
      setSpeech(saveSpeechSetting(azure ? 'azure' : 'device', { consent: azure }))
    }
    const needsSetup = Boolean(account.childName)
    setSignupGate(needsSetup)
    signInWith(account, needsSetup ? 'gate' : null)
    if (!needsSetup) setShowPrecheck(true)
  }
  // Email verification: the email and password wait here, in memory only (never in storage), for the sign-in
  // right after the code. Dropped when the code screen closes and as soon as that sign-in is done.
  const pendingAccount = useRef(null)
  useEffect(() => {
    if (panel !== 'verifyEmail') pendingAccount.current = null
  }, [panel])
  const signInWith = (account, next) => {
    pendingAccount.current = null
    rememberGuardian.current = account.remember !== false
    setGuardian((g) => signedIn(g, account))
    setPanel(next)
    settleChild()
    askConsentIfNeeded(next)
  }
  // Consent (PRIVACY_CONSENT_REQUIRED): read from GET /auth/consent after sign-in and whenever the guardian
  // menu opens, so a new document version asks again. Only the guardian sees the screen, never the child.
  const checkConsent = useCallback(async () => {
    const g = guardianRef.current
    if (!api.enabled || !g.token) return null
    const result = await api.consent(g.token)
    if (guardianRef.current.token !== g.token) return null
    if (result.status === 401) {
      setGuardian(expired)
      return null
    }
    const consent = readConsent(result.data)
    if (consent) setGuardian((current) => ({ ...current, consent }))
    return consent
  }, [setGuardian])
  // 가입 동의 저장 (signupConsent.js): 가입·인증 직후, 앱 시작, 아이 프로필이 생긴 뒤. 실패하면 기기에 남아 다음에 다시.
  // 저장되면 이미 동의한 것이라 기존 동의 화면('consent')은 뜨지 않는다.
  const savingConsent = useRef(null)
  const saveHeldConsent = useCallback(() => {
    if (savingConsent.current) return savingConsent.current
    const g = guardianRef.current
    savingConsent.current = flushConsent({ token: g.token, profileId: g.profileId }).then((status) => {
      const consent = readConsent(status)
      if (consent && guardianRef.current.token === g.token) {
        setGuardian((current) => ({ ...current, consent }))
        settleChild() // a server that requires consent makes the child profile only after it
      }
      return status
    }).catch(() => null).finally(() => { savingConsent.current = null })
    return savingConsent.current
  }, [setGuardian, settleChild])
  useEffect(() => {
    if (guardian.token && pendingConsent()) saveHeldConsent()
  }, [guardian.token, guardian.profileId, saveHeldConsent])
  // 음성 기능(이 기기)을 바꾸면 서버의 아이별 음성 인식 동의도 같이 (로그인하고 아이 프로필이 있을 때).
  function recordSpeechConsent(accepted) {
    const g = guardianRef.current
    if (!api.enabled || !g.token || !g.profileId) return
    api.mediaConsent(g.token, g.profileId).then((media) => {
      if (media.data?.version) api.setMediaConsent(g.token, g.profileId, 'azure_speech', { version: media.data.version, accepted })
    })
  }
  function askConsentIfNeeded(shown) {
    saveHeldConsent().then(checkConsent).then(() => {
      if (needsConsent(guardianRef.current) && panelRef.current === shown) setPanel('consent')
    })
  }
  // This child's camera/microphone/speech consent (GET /children/{id}/consent/media) and voice provider,
  // only on a server that requires consent. null until loaded: the child screens then go without them.
  const [media, setMedia] = useState(null)
  const loadMedia = useCallback(async () => {
    const g = guardianRef.current
    if (!api.enabled || !g.token || !g.profileId || !g.consent?.required) return
    const [consent, settings] = await Promise.all([api.mediaConsent(g.token, g.profileId), api.childSettings(g.token, g.profileId)])
    if (guardianRef.current.token !== g.token) return
    if (consent.status === 401) return setGuardian(expired)
    if (consent.data) setMedia({ ...consent.data, voiceProvider: settings.data?.settings?.voiceProvider ?? 'device' })
  }, [setGuardian])
  useEffect(() => {
    if (!guardian.token) setMedia(null)
    else loadMedia()
  }, [guardian.token, guardian.profileId, guardian.consent?.required, guardian.consent?.accepted, loadMedia])
  function withdrawn(status) {
    setGuardian((g) => ({ ...g, consent: { ...readConsent(status), required: true } }))
    loadMedia()
  }
  function consented(status) {
    setGuardian((g) => ({ ...g, consent: { ...readConsent(status), required: true } }))
    setPanel(entry.current === 'onboarding' ? (showPrecheck ? null : 'gate') : 'guardian')
    // Now the child profile can be made (or this device linked to it).
    settleChild()
    linkThisDevice()
  }

  return (
    <NarrationVoice.Provider value={friend.id}>
      <MediaAccess.Provider value={mediaAccess(guardian.consent, media)}>
      {!showEntrance && (
        <a href="#main-content" className="skip-link">
          본문으로 가기
        </a>
      )}
      {storageUnavailable && (
        <p className="notice" role="status">
          이 브라우저에는 기록을 저장할 수 없어요. 지금 열린 화면에서 산책을 계속할 수 있어요.
        </p>
      )}
      {showEntrance && !showPrecheck && (
        <ForestEntrance
          friend={friend}
          finished={page === 'welcome' && finished}
          resuming={['placement', 'ready', 'lesson'].includes(page)}
          hidden={Boolean(panel)}
          onEnter={enterForest}
        />
      )}
      {!showEntrance && !showPrecheck && (
        <main
          id="main-content"
          className={'immersive-scene' + (page === 'lesson' ? ' has-route' : '')}
          tabIndex="-1"
        >
          <img
            className={'scene-landscape' + (inTale ? ' tale-landscape' : '')}
            src={asset(landscape)}
            data-tale={inTale ? topic.id : undefined}
            alt=""
          />
          {page === 'lesson' && (
            <JourneyProgress
              friend={friend}
              step={session.step}
              completed={session.activity?.step === session.step && session.activity?.topic === topic.id && session.activity?.completed}
            />
          )}
          <NarrationActive.Provider value={!panel}>
            <div className="scene-content">
              <CardPortrait.Provider value={session.cardPortrait}>
                  {page === 'placement' && (
                    <LevelTest progress={session} onUpdate={move} onDone={afterTest} friend={friend} active={!panel} />
                  )}
                  {page === 'ready' && (
                    <LessonReady friend={friend} level={session.level}
                      onStart={() => move({ page: 'lesson', step: 0, activity: null })} />
                  )}
                  {page === 'lesson' && (
                    <Lesson
                      progress={session}
                      onUpdate={move}
                      onReplayDone={endReplay}
                      onEndTale={endJoyTale}
                      onComplete={() => {
                        setResuming(false)
                        history.current = []
                        if (session.walkId) api.completeWalk(session.walkId)
                        setSession(finishWalk)
                      }}
                      friend={friend}
                      topic={topic}
                      active={!panel}
                    />
                  )}
                  {(page === 'praise' || page === 'stickers') && (
                    <Reward
                      page={page}
                      praiseLine={topic.id === 'joy' ? JOY_PRAISE : undefined}
                      friend={friend}
                      records={session.records}
                      today={session.day}
                      childName={childName}
                      nextTopic={session.onboarded ? nextStickerTopic(session) : null}
                      onNext={() => {
                        history.current = []
                        setSession((current) => startNextStickerLesson(current))
                      }}
                      onBook={() => patch({ page: 'stickers' })}
                      onFinish={() => setSession((current) => forToday({ ...current, page: 'welcome' }))}
                    />
                  )}
              </CardPortrait.Provider>
            </div>
          </NarrationActive.Provider>
          <div className="scene-resume" role="status">
            {resuming && <span>{resumePrompt}</span>}
          </div>
          {/* The stamp board opened from today's 동화 놀이 끝 화면: ← 돌아가기 goes back to it ('동화 놀이를 마쳤어요',
            the date and the three stickers; the walk is already done, so no new walk starts there). */}
          {page === 'stickers' && !session.reviewTopicId && session.records.some((record) => record.date === session.day) && (
            <div className="scene-back">
              <button className="scene-tool" type="button" aria-label="돌아가기"
                onClick={() => patch({ page: 'lesson', step: 2, activity: { step: 2, topic: topic.id, completed: true } })}>
                <ArrowLeft aria-hidden="true" />
              </button>
            </div>
          )}
          {(learning || page === 'ready') && (
            <div className="scene-back">
              <button className="scene-tool" type="button" onClick={previousScene} aria-label="이전">
                <ArrowLeft aria-hidden="true" />
              </button>
            </div>
          )}
          <div className="scene-footer">
            <SceneTools
              learning={learning}
              resting={panel === 'rest'}
              onGuard={() => open('gate', 'guardian')}
              onRest={() => open('rest', 'rest')}
            />
          </div>
        </main>
      )}
      {showPrecheck && (
        <LearningPrecheck
          background={asset('art/forest-gate.webp')}
          childName={childName}
          onComplete={finishPrecheck} />
      )}
      <Panel
        mode={panel}
        onboarding={entry.current === 'onboarding'}
        signupGate={entry.current === 'onboarding' && signupGate}
        cardPortrait={session.cardPortrait}
        onCardPortrait={(cardPortrait) => {
          patch({ cardPortrait })
          setPanel(entry.current === 'onboarding' ? 'chooseFriend' : 'guardian')
        }}
        onUnlock={() => {
          if (entry.current === 'onboarding') {
            setPanel(null)
            setShowPrecheck(true)
            return
          }
          setPanel('guardian')
          askConsentIfNeeded('guardian')
        }}
        onChooseFirstFriend={chooseFirstFriend}
        onStartPlacement={startPlacement}
        onClose={closePanel}
        friend={friend}
        friends={friends}
        onFriend={chooseFriend}
        records={session.records}
        onOpen={openPanel}
        recipient={recipient}
        signupEmail={signupDraft.current ?? recipient}
        onSignupDraft={(email) => { signupDraft.current = email }}
        onAccountDone={completeAccount}
        onRetest={retest}
        practiceLevel={session.level}
        canAdjustPractice={session.onboarded && page !== 'lesson' && page !== 'placement'}
        onPracticeLevel={(level) => patch({ level })}
        accountEnabled={api.enabled}
        speech={speech}
        speechServer={speechServer}
        onSpeech={(provider, consent) => {
          setSpeech(saveSpeechSetting(provider, { consent }))
          recordSpeechConsent(provider === 'azure')
        }}
        onSpeechConsent={(accepted) => setSpeech(saveSpeechSetting(accepted ? 'azure' : 'device', { consent: accepted }))}
        guardian={guardian}
        linkNote={linkNote}
        onSignedIn={(account) => entry.current === 'onboarding' ? signInFirstVisit(account) : signInWith(account, 'guardianAccount')}
        onVerify={(account) => {
          pendingAccount.current = account
          setPanel('verifyEmail')
        }}
        pendingAccount={pendingAccount.current}
        onVerified={(account) => entry.current === 'onboarding' ? signInFirstVisit(account) : signInWith(account, 'guardian')}
        onConsented={consented}
        media={media}
        onReloadMedia={loadMedia}
        onWithdrawn={withdrawn}
        onEnsureChild={settleChild}
        onSignOut={signOut}
        onExpired={onExpired}
        onDeleted={forgetAccount}
        onBack={backTo ? () => setPanel(backTo) : undefined}
        level={session.onboarded ? session.level : null}
      />
      </MediaAccess.Provider>
    </NarrationVoice.Provider>
  )
}
export default App
