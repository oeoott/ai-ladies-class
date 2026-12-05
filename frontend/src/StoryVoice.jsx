import { useEffect, useRef, useState } from 'react'
import { setMicOpen, stopNarration } from './narration.js'
import { azureSpeech } from './speechEngine.js'

const language = { langs: ['ko-KR'], processLocally: true }
const normalize = (text) => text.normalize('NFKC').replace(/[^\p{L}\p{N}]/gu, '').toLowerCase()

// Azure (guardian's choice, server configured): any browser with a microphone API. Otherwise only browsers
// that recognise Korean on the device (processLocally), as before.
export function voiceSupported() {
  if (azureSpeech()) return Boolean(globalThis.navigator?.mediaDevices?.getUserMedia)
  const Recognition = window.SpeechRecognition ?? window.webkitSpeechRecognition
  return Boolean(Recognition?.available && 'processLocally' in Recognition.prototype)
}

// Guidance lines for the one note under the choices (StoryQuestion places it).
export const VOICE_LINES = {
  listening: '듣고 있어요. 친구에게 하고 싶은 말을 해 보아요.',
  // Recognition failed or heard nothing: tap instead.
  useChoices: '화면에서 하고 싶은 말을 눌러 보아요.',
  // A sentence was heard but got no reply (no server, or the server sent the child back to the choices).
  heardUseChoices: '잘 들었어요. 이번에는 하고 싶은 말을 눌러 보아요.',
}

// How long the microphone stays open: after the child starts speaking, until this much quiet; never longer
// than LISTEN_MAX_MS in all. '다 말했어요' ends it earlier.
export const LISTEN_SILENCE_MS = 2000
export const LISTEN_MAX_MS = 10000

// onHeard receives every heard sentence, even one that is a choice's words (the friend answers what was said;
// only a tapped choice gets the choice's own line); without onHeard a choice's words pick that choice. onStatus gets
// { listening, message, words } so the lesson can show '듣고 있어요', the words heard so far in my bubble and the
// friend's 'listen' pose. Only the buttons are rendered here.
// manualEnd: never stop on quiet; only '다 말했어요' ends it, and
// then onHeard gets what was heard ('' for nothing). onFail: listening could not run (instead of the choices).
export function StoryVoice({ choices, onReply, onHeard, onStatus, onFail, manualEnd = false, waiting = false, active, primary = false }) {
  const look = primary ? 'edu-primary' : 'edu-secondary'
  const Recognition = window.SpeechRecognition ?? window.webkitSpeechRecognition
  const supported = voiceSupported()
  const [status, setStatus] = useState('idle')
  const [message, setMessage] = useState('')
  const [words, setWords] = useState('')
  const pending = useRef(null)
  const report = useRef(onStatus)
  report.current = onStatus
  useEffect(() => {
    report.current?.({ listening: status === 'listening', message, words })
  }, [status, message, words])
  // A recognised choice moves the scene on while still 'listening': clear the pose when this goes away.
  useEffect(() => () => report.current?.({ listening: false, message: '', words: '' }), [])

  function cancel() {
    const request = pending.current
    pending.current = null
    request?.stopTimers?.()
    request?.recognition?.abort()
    setMicOpen(false)
  }

  // The 2-second quiet and 10-second limits, the same for both engines. finish() keeps what was heard.
  function timers(request, finish) {
    if (manualEnd) {
      request.stopTimers = () => {}
      request.heardSomething = () => {}
      return
    }
    let quiet
    const limit = setTimeout(finish, LISTEN_MAX_MS)
    request.stopTimers = () => { clearTimeout(quiet); clearTimeout(limit) }
    request.heardSomething = () => {
      clearTimeout(quiet)
      quiet = setTimeout(finish, LISTEN_SILENCE_MS)
    }
  }

  // What was heard → a choice (same words), or a sentence for the friend. Nothing → the choices.
  function heard(sentence) {
    const text = sentence?.trim()
    setWords('')
    if (manualEnd) {
      setStatus('idle')
      setMessage('')
      return onHeard?.(text || '')
    }
    if (!text) return useChoices()
    const index = choices.findIndex((choice) => normalize(choice) === normalize(text))
    setStatus('idle')
    setMessage('')
    if (onHeard) {
      Promise.resolve(onHeard(text)).then((answered) => {
        if (answered === false) useChoices(true)
      })
    } else if (index >= 0) onReply(index, 'voice')
    else useChoices()
  }

  // Azure STT: the microphone opens only now; the result is ignored if the scene moved on or was cancelled.
  async function beginAzure(azure) {
    const request = {}
    pending.current = request
    setStatus('preparing')
    stopNarration()
    setMicOpen(true)
    const run = azure.listen({
      onStart: () => {
        if (pending.current !== request) return
        setStatus('listening')
        setMessage(VOICE_LINES.listening)
      },
      onPartial: (text) => {
        if (pending.current !== request) return
        setWords(text)
        if (text) request.heardSomething()
      },
    })
    request.recognition = { abort: () => run.cancel() }
    request.finish = () => run.finish()
    timers(request, () => run.finish())
    const sentence = await run.result
    if (pending.current !== request) return
    pending.current = null
    request.stopTimers()
    setMicOpen(false)
    heard(sentence) // nothing heard, permission refused, no token, network: the choices
  }

  useEffect(() => {
    if (!active) {
      setStatus('idle')
      setMessage('')
      setWords('')
      return
    }
    const onVisibility = () => {
      if (!document.hidden) return
      cancel()
      setStatus('idle')
      setMessage('')
      setWords('')
    }
    document.addEventListener('visibilitychange', onVisibility)
    window.addEventListener('pagehide', cancel)
    return () => {
      cancel()
      document.removeEventListener('visibilitychange', onVisibility)
      window.removeEventListener('pagehide', cancel)
    }
  }, [active])

  function useChoices(heard = false) {
    if (onFail) { setStatus('idle'); setWords(''); setMessage(''); return onFail() }
    setStatus('idle')
    setWords('')
    setMessage(heard ? VOICE_LINES.heardUseChoices : VOICE_LINES.useChoices)
  }

  async function begin() {
    if (pending.current || !supported || !active || document.hidden) return
    setMessage('')
    setWords('')
    const azure = azureSpeech()
    if (azure) return beginAzure(azure)
    const request = {}
    pending.current = request
    setStatus('preparing')
    try {
      if (status === 'download') {
        const installed = await Recognition.install(language)
        if (pending.current !== request) return
        pending.current = null
        if (installed) {
          setStatus('ready')
          setMessage('준비됐어요. 말로 답하기를 눌러 보아요.')
        } else useChoices()
        return
      }

      const availability = status === 'ready' ? 'available' : await Recognition.available(language)
      if (pending.current !== request) return
      if (availability !== 'available') {
        pending.current = null
        if (availability === 'downloadable' && Recognition.install) {
          setStatus('download')
          setMessage('말로 답하려면 한국어 음성 인식을 먼저 준비해요.')
        } else useChoices()
        return
      }

      const recognition = new Recognition()
      request.recognition = recognition
      recognition.lang = language.langs[0]
      recognition.processLocally = true
      // Keep listening through short pauses (the browser would stop at the first one) and show the words as
      // they come; StoryVoice decides when it is over.
      recognition.continuous = true
      recognition.interimResults = true
      let finals = ''
      let interim = ''
      const sofar = () => (finals + ' ' + interim).replace(/\s+/g, ' ').trim()
      const finish = () => {
        if (pending.current !== request) return
        request.ended = true
        pending.current = null
        request.stopTimers()
        try { recognition.stop() } catch { /* already stopped */ }
        setMicOpen(false)
        heard(sofar())
      }
      request.finish = finish
      timers(request, finish)
      recognition.onstart = () => {
        if (pending.current !== request) return
        setStatus('listening')
        setMessage(VOICE_LINES.listening)
      }
      recognition.onresult = (event) => {
        if (pending.current !== request) return
        interim = ''
        for (let i = event.resultIndex; i < event.results.length; i += 1) {
          const result = event.results[i]
          const transcript = result?.[0]?.transcript ?? ''
          if (result?.isFinal) finals += ' ' + transcript
          else interim += transcript
        }
        setWords(sofar())
        if (sofar()) request.heardSomething()
      }
      // manualEnd: the browser stops on its own after a quiet while; listen again until '다 말했어요'.
      recognition.onerror = recognition.onend = () => {
        if (manualEnd && pending.current === request && !request.ended) {
          try { recognition.start(); return } catch { /* could not restart */ }
        }
        finish()
      }
      stopNarration()
      setMicOpen(true)
      recognition.start()
    } catch {
      if (pending.current !== request) return
      cancel()
      useChoices()
    }
  }

  if (!supported) return null
  return status === 'listening' ? (
    <button type="button" className={look} onClick={() => pending.current?.finish?.()}>다 말했어요</button>
  ) : (
    <button type="button" className={look} onClick={begin} disabled={!active || waiting || status === 'preparing'}>
      {status === 'download' ? '한국어 음성 준비하기' : status === 'preparing' ? '준비 중이에요' : '말로 답하기'}
    </button>
  )
}
