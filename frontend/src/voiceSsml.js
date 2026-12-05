// The reading voices (voices.json) as Azure SSML and as browser-voice settings, so a line without a recording
// sounds the same wherever it is read: the friend (raon) or the narrator.
import voices from './voices.json' with { type: 'json' }

export { voices }

const escape = (text) => String(text).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  .replace(/"/g, '&quot;').replace(/'/g, '&apos;')

export function voiceSsml(text, voice) {
  const volume = Number.isFinite(voice.volume) ? ` volume="${voice.volume}"` : ''
  let body = `<prosody rate="${voice.rate}" pitch="${voice.pitch}"${volume}>${escape(text)}</prosody>`
  if (voice.style) body = `<mstts:express-as style="${voice.style}" styledegree="${voice.styleDegree || 1}">${body}</mstts:express-as>`
  return '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xmlns:mstts="https://www.w3.org/2001/mstts" '
    + `xml:lang="ko-KR"><voice name="${voice.name}">${body}</voice></speak>`
}

// '-5%' → 0.95 of the normal rate; '+10%' pitch → 1.1. The browser voice keeps the same speed and height.
const percent = (value) => {
  const n = Number.parseFloat(String(value ?? '0').replace('%', ''))
  return Number.isFinite(n) ? n / 100 : 0
}
export function browserProsody(voice) {
  return { rate: Math.min(2, Math.max(0.5, 1 + percent(voice?.rate))), pitch: Math.min(2, Math.max(0, 1 + percent(voice?.pitch))) }
}
