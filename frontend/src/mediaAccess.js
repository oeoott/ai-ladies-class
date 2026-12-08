import { createContext, useContext } from 'react'
import { cameraAllowed } from './signupConsent.js'

// Whether the child screens may use the camera (표정 거울) and the microphone (말로 답하기).
// Both stay on unless the server requires consent (PRIVACY_CONSENT_REQUIRED) and the guardian has not turned
// them on for this child: then the child goes on without them (looking at the pictures, tapping the choices),
// with no word about consent on the child's screen.
export const MediaAccess = createContext({ camera: true, microphone: true })
export const useMediaAccess = () => useContext(MediaAccess)

// From the guardian state (guardian.js) and GET /children/{id}/consent/media (null until it has come).
// 가입 동의에서 카메라를 거부한 기기(signupConsent.js cameraAllowed)는 서버 설정과 관계없이 카메라 없이 한다.
export function mediaAccess(consent, media, camera = cameraAllowed()) {
  if (!consent?.required) return { camera, microphone: true }
  return { camera: camera && media?.cameraEligible === true, microphone: media?.microphoneEligible === true }
}

// '카메라 켜짐 · 마이크 꺼짐' for the settings tile.
export function mediaSummary(media) {
  if (!media) return null
  const state = (on) => (on ? '켜짐' : '꺼짐')
  return `카메라 ${state(media.cameraEligible)} · 마이크 ${state(media.microphoneEligible)}`
}

// The dashboard's line about records not saved, naming only what is off. null when both are on (or unknown).
export function mediaOffLine(media) {
  if (!media) return null
  const off = [!media.cameraEligible && '카메라', !media.microphoneEligible && '마이크'].filter(Boolean)
  return off.length ? `${off.join('·')} 동의가 꺼져 있어 일부 기록이 저장되지 않아요.` : null
}

// Camera, microphone and speech are turned on and off (켬/끔); only the guardian consent is agreed or withdrawn.
export const consentState = (row) => (row.scope === 'general' ? (row.accepted ? '동의' : '철회') : (row.accepted ? '켬' : '끔'))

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
