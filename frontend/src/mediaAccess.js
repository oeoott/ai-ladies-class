import { createContext, useContext } from 'react'

// Whether the child screens may use the camera (표정 거울) and the microphone (말로 답하기).
// Both stay on unless the server requires consent (PRIVACY_CONSENT_REQUIRED) and the guardian has not turned
// them on for this child: then the child goes on without them (looking at the pictures, tapping the choices),
// with no word about consent on the child's screen.
export const MediaAccess = createContext({ camera: true, microphone: true })
export const useMediaAccess = () => useContext(MediaAccess)

// From the guardian state (guardian.js) and GET /children/{id}/consent/media (null until it has come).
export function mediaAccess(consent, media) {
  if (!consent?.required) return { camera: true, microphone: true }
  return { camera: media?.cameraEligible === true, microphone: media?.microphoneEligible === true }
}

// '카메라 켜짐 · 마이크 꺼짐' for the settings tile.
export function mediaSummary(media) {
  if (!media) return null
  const state = (on) => (on ? '켜짐' : '꺼짐')
  return `카메라 ${state(media.cameraEligible)} · 마이크 ${state(media.microphoneEligible)}`
}

const NAMES = { general: '개인정보 수집·이용', camera: '카메라', microphone: '마이크', azure_speech: '음성 인식' }

// Guardian consent and this child's camera/microphone/speech records together, newest first.
export function consentRows(general = [], perChild = []) {
  const rows = [
    ...general.map((item) => ({ at: item.accepted ? item.acceptedAt : item.withdrawnAt, scope: 'general', accepted: item.accepted })),
    ...perChild.map((item) => ({ at: item.recordedAt, scope: item.scope, accepted: item.accepted })),
  ].filter((row) => row.at !== null && row.at !== undefined)
  const time = (row) => new Date(typeof row.at === 'number' ? row.at * 1000 : row.at).getTime() || 0
  return rows.sort((a, b) => time(b) - time(a)).map((row) => ({ ...row, name: NAMES[row.scope] || row.scope }))
}
