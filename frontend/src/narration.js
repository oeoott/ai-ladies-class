import { createContext, useContext, useEffect, useEffectEvent } from 'react'
import lionAudio from './raon-audio.js'
import storyNarratorAudio from './story-narrator-audio.js'
import { browserProsody, voices } from './voiceSsml.js'

export const NarrationActive = createContext(true)
export const NarrationVoice = createContext(null)
let current
// Azure TTS when the server has it: { speak, stopSpeaking }. Without it the browser voice reads. Recorded clips
// always come first. Two voices (voices.json): 'raon' for the friend's lines, 'narrator' for the tale's
// narration, so a line without a recording still sounds like the one who says it.
let provider = null
// While the microphone is open ('말로 답하기'), nothing is read aloud: the friend's voice must not reach it.
let micOpen = false

export function setSpeechProvider(next) {
  if (!current?.pause) stopNarration()
  provider = next
}

export function setMicOpen(open) {
  micOpen = Boolean(open)
  if (micOpen) stopNarration()
}

export const isMicOpen = () => micOpen

export function stopNarration() {
  provider?.stopSpeaking?.()
  if (!current) return
  const playing = current
  current = null
  playing.pause?.()
  playing.stop?.()
  delete document.documentElement.dataset.talking
  window.speechSynthesis?.cancel()
}

export function narrate(text, { onStart, onEnd, recording, role = 'raon', liveVoice } = {}) {
  stopNarration()
  if (!text || document.hidden || micOpen) return
  if (recording && window.Audio) {
    const clip = new window.Audio(recording)
    current = clip
    clip.onplaying = () => {
      if (current !== clip) return
      document.documentElement.dataset.talking = 'true'
      onStart?.()
    }
    clip.onpause = clip.onwaiting = () => {
      if (current === clip) delete document.documentElement.dataset.talking
    }
    clip.onended = () => {
      if (current !== clip) return
      current = null
      delete document.documentElement.dataset.talking
      onEnd?.()
    }
    const fallback = () => {
      if (current === clip) narrate(text, { onStart, onEnd, role, liveVoice })
    }
    clip.onerror = fallback
    clip.play().catch(fallback)
    return
  }
  if (provider) {
    const handle = {}
    current = handle
    const turn = provider.speak(text, {
      voice: liveVoice || voices[role] || voices.raon,
      // Always played as one audio element: the talking state follows its real playing / ended events (the SDK
      // speaker's end comes late), so the mouth stops when the voice does.
      buffered: true,
      onStart: () => {
        if (current !== handle) return
        document.documentElement.dataset.talking = 'true'
        onStart?.()
      },
      onEnd: () => {
        if (current !== handle) return
        current = null
        delete document.documentElement.dataset.talking
        onEnd?.()
      },
      // Azure failed (no token, network): read with the browser voice instead
      onError: () => {
        if (current !== handle) return
        current = null
        delete document.documentElement.dataset.talking
        if (!liveVoice) speakWithBrowser(text, { onStart, onEnd, role })
      },
    })
    handle.stop = () => turn?.stop?.()
    return
  }
  if (!liveVoice) speakWithBrowser(text, { onStart, onEnd, role })
}

// Chrome lists its voices only after a moment: the first line waits for them (at most 1.5 s), so it is read
// with the same Korean voice as the rest instead of the default one.
let voicesReady = null
let voicesWaited = false // waited once already: a browser with no voices at all does not wait again
export function waitForVoices(synth, timeout = 1500) {
  if (voicesWaited || synth.getVoices().length) return null
  voicesReady ??= new Promise((resolve) => {
    const done = () => {
      voicesWaited = true
      synth.removeEventListener?.('voiceschanged', done)
      resolve()
    }
    synth.addEventListener?.('voiceschanged', done)
    setTimeout(done, timeout)
  })
  return voicesReady
}

function speakWithBrowser(text, { onStart, onEnd, role = 'raon' } = {}) {
  if (micOpen || document.hidden) return
  const synth = window.speechSynthesis
  if (!synth || !window.SpeechSynthesisUtterance) return
  const waiting = waitForVoices(synth)
  if (waiting) {
    const handle = { stop() {} }
    current = handle
    waiting.then(() => {
      if (current !== handle) return // stopped or another line started while waiting
      current = null
      speakWithBrowser(text, { onStart, onEnd, role })
    })
    return
  }
  const koreanVoices = synth.getVoices().filter(v => /^ko(?:[-_]|$)/i.test(v.lang))
  const voice = koreanVoices.find(v => /premium|enhanced|natural|고품질/i.test(v.name)) ||
    koreanVoices.find(v => v.localService) || koreanVoices[0]
  const line = new window.SpeechSynthesisUtterance(text)
  line.lang = 'ko-KR'
  if (voice) line.voice = voice
  const prosody = browserProsody(voices[role] || voices.raon)
  line.rate = prosody.rate
  line.pitch = prosody.pitch
  current = line
  line.onresume = () => {
    if (current === line) document.documentElement.dataset.talking = 'true'
  }
  line.onstart = () => {
    if (current !== line) return
    line.onresume()
    onStart?.()
  }
  line.onpause = () => {
    if (current === line) delete document.documentElement.dataset.talking
  }
  function end() {
    if (current !== line) return false
    current = null
    delete document.documentElement.dataset.talking
    return true
  }
  line.onerror = end
  line.onend = () => {
    if (end()) onEnd?.()
  }
  synth.speak(line)
}

// What to play for a line: a recording found by `text` (recordings say '숲 친구' where a tale has {친구}),
// otherwise the machine voice reads `spoken` — the line as the screen shows it, with the friend's name.
// Narration (narrator) uses only the narrator's recordings and voice; every other line is the friend's (Raon's
// recordings for the lion, then the raon voice).
export function voiceFor(text, { narrator = false, voice = null, spoken } = {}) {
  const base = import.meta.env?.BASE_URL ?? '/'
  const narrationFile = narrator && Object.hasOwn(storyNarratorAudio, text) ? storyNarratorAudio[text] : null
  const raonFile = !narrator && voice === 'lion' && Object.hasOwn(lionAudio, text) ? lionAudio[text] : null
  const recording = narrationFile ? base + 'audio/narrator/' + narrationFile
    : raonFile ? base + 'audio/raon/' + raonFile : undefined
  // A clip that fails to load falls back to the machine voice, so `speak` is used then too.
  return { recording, speak: spoken || text, role: narrator ? 'narrator' : 'raon' }
}

// spoken: what the machine voice reads when there is no recording (voiceFor). hold: the pause after the line
// before onComplete (ms).
export function useNarration(text, onComplete, narrator = false, { spoken, hold = 2000, liveVoice, cue, onPlaybackStart, recordingUrl } = {}) {
  const active = useContext(NarrationActive)
  const voice = useContext(NarrationVoice)
  const { recording, speak, role } = voiceFor(text, { narrator, voice, spoken })
  const autoAdvance = Boolean(onComplete)
  const complete = useEffectEvent(() => onComplete?.())
  const playbackStarted = useEffectEvent(() => onPlaybackStart?.())
  useEffect(() => {
    if (!active || !text) return
    let timer
    const readingTime = Math.max(6500, speak.length * 140)
    const holdAfterNarration = hold
    const pause = () => {
      clearTimeout(timer)
      stopNarration()
    }
    const advanceAfter = (delay) => {
      clearTimeout(timer)
      timer = window.setTimeout(() => {
        if (document.hidden) return
        const playing = current && (window.speechSynthesis?.speaking ||
          (current.paused === false && current.readyState >= 3))
        if (playing) advanceAfter(holdAfterNarration)
        else complete()
      }, delay)
    }
    const start = () => {
      if (document.hidden) return
      if (autoAdvance) advanceAfter(readingTime + holdAfterNarration)
      narrate(speak, {
        recording: recordingUrl || (liveVoice ? undefined : recording),
        role,
        liveVoice,
        onStart: () => {
          if (autoAdvance) advanceAfter(30000)
          playbackStarted()
        },
        onEnd: autoAdvance ? () => advanceAfter(holdAfterNarration) : undefined,
      })
    }
    const onVisibilityChange = () => {
      if (document.hidden) pause()
      else if (autoAdvance || recordingUrl) start()
    }
    start()
    document.addEventListener('visibilitychange', onVisibilityChange)
    window.addEventListener('pagehide', pause)
    return () => {
      document.removeEventListener('visibilitychange', onVisibilityChange)
      window.removeEventListener('pagehide', pause)
      pause()
    }
  }, [text, speak, active, autoAdvance, recording, role, hold, liveVoice, cue, recordingUrl])
}
