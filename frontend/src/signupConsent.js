// 가입 동의 (첫 방문 회원가입 3단계)를 계정에 저장한다.
// - 동의는 가입 화면에서 받고, 저장은 가입(또는 이메일 인증) 직후에 한다.
// - 저장이 끝날 때까지 받은 동의를 이 기기(localStorage)에 들고 있다가, 실패하면 다음 기회(앱 시작, 로그인)에 다시
//   저장한다. 다 저장하면 지운다.
// - 항목: privacy·guardian(필수), camera·azure_speech(선택). 전체 동의 기록(POST /auth/consent의 items)에 항목별 동의
//   여부와 시각을 남기고, 선택 두 항목은 아이별 동의(PUT /children/{id}/consent/media/camera, azure_speech)에도 남긴다.
// - 카메라 동의 여부는 이 기기에도 둔다(cameraAllowed): 거부하면 서버 설정과 관계없이 표정 거울을 카메라 없이 한다.
import { api } from './api.js'

export const CONSENT_ITEMS = ['privacy', 'guardian', 'camera', 'azure_speech']
export const REQUIRED_ITEMS = ['privacy', 'guardian']
const PENDING_KEY = 'maeum-forest.consent-pending.v1'
const CAMERA_KEY = 'maeum-forest.camera-consent.v1'

const store = () => globalThis.localStorage

function read(key) {
  try {
    return JSON.parse(store()?.getItem(key) ?? 'null')
  } catch {
    return null
  }
}
function write(key, value) {
  try {
    if (value === null) store()?.removeItem(key)
    else store()?.setItem(key, JSON.stringify(value))
  } catch {
    // storage full or blocked: the consent is still sent once now
  }
}

export const requiredAgreed = (items) => REQUIRED_ITEMS.every((name) => items?.[name] === true)

// Holds the consent until it is saved: { items, general: saved to /auth/consent?, media: saved per child? }
export function holdConsent(items) {
  const clean = Object.fromEntries(CONSENT_ITEMS.map((name) => [name, items?.[name] === true]))
  write(PENDING_KEY, { items: clean, general: false, media: false })
  write(CAMERA_KEY, { allowed: clean.camera })
}
export const pendingConsent = () => {
  const value = read(PENDING_KEY)
  return value && typeof value.items === 'object' ? value : null
}

export function cameraConsent() {
  const value = read(CAMERA_KEY)?.allowed
  return typeof value === 'boolean' ? value : null
}
// false only when the guardian refused the camera at sign-up on this device.
export const cameraAllowed = () => cameraConsent() !== false
// 보호자 메뉴 '개인정보·권한'에서 카메라를 켜고 끄면 이 기기 값도 같이 바꾼다.
export const setCameraAllowed = (allowed) => write(CAMERA_KEY, { allowed: allowed === true })

// Saves what is still pending. Returns the general consent status when it was saved now (else null).
// Needs the guardian token; the per-child part waits for the child profile (profileId).
export async function flushConsent({ token, profileId }) {
  const pending = pendingConsent()
  if (!api.enabled || !token || !pending) return null
  let status = null
  if (!pending.general) {
    const current = await api.consent(token)
    const version = current.data?.version
    if (!version) return null
    if (current.data.accepted && current.data.items) {
      // Already agreed with items (another try got through): keep that record.
      status = current.data
    } else {
      const saved = await api.acceptConsent(token, version, pending.items)
      if (!saved.data?.accepted) return null
      status = saved.data
    }
    pending.general = true
    write(PENDING_KEY, pending)
  }
  if (profileId && !pending.media) {
    const media = await api.mediaConsent(token, profileId)
    const version = media.data?.version
    if (!version) return status
    for (const scope of ['camera', 'azure_speech']) {
      const result = await api.setMediaConsent(token, profileId, scope, { version, accepted: pending.items[scope] })
      if (!result.data) return status
    }
    write(PENDING_KEY, null)
  }
  return status
}
