// 개인정보·권한 (only on a server that requires consent, PRIVACY_CONSENT_REQUIRED): this child's camera,
// microphone and speech recognition, the consent records, and withdrawing consent.
// Children never see these screens; without a permission the child's screen goes on without that device.
import { useEffect, useId, useRef, useState } from 'react'
import { Icon } from './PanelIcon.jsx'
import { api } from './api.js'
import { problem } from './GuardianAccount.jsx'
import { consentRows, consentState } from './mediaAccess.js'
import { setCameraAllowed } from './signupConsent.js'

// One line each, true to what the app does: camera video and voice never leave the device (CLAUDE.md);
// with Azure speech recognition the voice is sent to Azure to become text.
const SCOPES = [
  { scope: 'camera', name: '카메라', about: '표정 거울에서 아이 얼굴을 화면에 비춰요. 영상은 기기 밖으로 보내지 않아요.',
    on: (m) => m.cameraEligible, setting: 'cameraEnabled' },
  { scope: 'microphone', name: '마이크', about: '동화 대화에서 말로 답해요. 소리는 보내지 않고 알아들은 문장만 보내요.',
    on: (m) => m.microphoneEligible, setting: 'microphoneEnabled' },
  // Shown only when this child's voice provider is Azure; the app never changes the provider.
  { scope: 'azure_speech', name: '음성 인식', about: '말을 글로 바꿀 때 목소리를 Azure 음성 인식으로 보내요.',
    on: (m) => m.azureSpeech, azure: true },
]

export function ConsentSwitch({ id, on, disabled, onChange, label }) {
  return (
    <button id={id} type="button" role="switch" aria-checked={on} aria-label={label} disabled={disabled}
      className="forest-switch" onClick={() => onChange(!on)}>
      <span aria-hidden="true" />
    </button>
  )
}

export function GuardianPrivacy({ guardian, media, onReload, onOpen, onExpired, onSpeechConsent }) {
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState('')
  const id = useId()
  const alive = useRef(true)
  useEffect(() => () => { alive.current = false }, [])
  useEffect(() => {
    if (!media && guardian.consent?.accepted) onReload()
  }, [media, guardian.consent?.accepted, onReload])

  async function change({ scope, setting }, accepted) {
    if (busy) return
    setBusy(scope)
    setError('')
    const result = await api.setMediaConsent(guardian.token, guardian.profileId, scope, { version: media.version, accepted })
    if (!alive.current) return
    if (result.status === 401) return onExpired()
    if (!result.data) {
      setBusy(null)
      if (result.status === 409) {
        onReload()
        return setError('동의 내용이 바뀌었어요. 다시 눌러 주세요.')
      }
      if (result.status === 403) return setError('개인정보 동의를 먼저 해 주세요.')
      return setError(problem(result))
    }
    // 가입 동의와 같은 값: 카메라는 이 기기 값도, 음성 인식은 보호자 메뉴 '음성 기능'(이 기기)도 같이 바꾼다.
    if (scope === 'camera') setCameraAllowed(accepted)
    if (scope === 'azure_speech') onSpeechConsent?.(accepted)
    // Camera and microphone also need the child's learning setting on (or off) to be used.
    if (setting) await api.patchChildSettings(guardian.token, guardian.profileId, { [setting]: accepted })
    if (!alive.current) return
    await onReload()
    if (alive.current) setBusy(null)
  }

  if (!guardian.consent?.accepted) {
    return (
      <>
        <p className="forest-panel-note">개인정보 동의를 마치면 카메라와 마이크를 켤 수 있어요.</p>
        <button type="button" className="forest-panel-primary" onClick={() => onOpen('consent')}>
          동의하러 가기 <Icon name="next" size={18} />
        </button>
      </>
    )
  }
  if (!guardian.profileId || !media) {
    return <p className="forest-panel-note" role="status">불러오고 있어요.</p>
  }
  const shown = SCOPES.filter((item) => !item.azure || media.voiceProvider === 'azure')
  return (
    <>
      <ul className="forest-permissions">
        {shown.map((item) => (
          <li key={item.scope}>
            <label htmlFor={id + item.scope}>
              <strong>{item.name}</strong>
              <span>{item.about}</span>
            </label>
            <ConsentSwitch id={id + item.scope} label={item.name} on={Boolean(item.on(media))} disabled={busy !== null}
              onChange={(on) => change(item, on)} />
          </li>
        ))}
      </ul>
      {error && <p className="forest-field-error" role="alert">{error}</p>}
      <button type="button" className="forest-panel-secondary" onClick={() => onOpen('consentHistory')}>
        동의 기록 보기
      </button>
      <div className="forest-account-delete">
        <button type="button" className="forest-panel-link" onClick={() => onOpen('withdraw')}>개인정보 동의 철회</button>
      </div>
    </>
  )
}

function when(value) {
  const date = new Date(typeof value === 'number' ? value * 1000 : value)
  if (Number.isNaN(date.getTime())) return ''
  return new Intl.DateTimeFormat('ko-KR', { month: 'long', day: 'numeric', hour: '2-digit', minute: '2-digit' }).format(date)
}

export function GuardianConsentHistory({ guardian, onExpired }) {
  const [rows, setRows] = useState(null)
  const [failed, setFailed] = useState(null)
  useEffect(() => {
    let alive = true
    Promise.all([
      api.consentHistory(guardian.token),
      guardian.profileId ? api.mediaHistory(guardian.token, guardian.profileId) : Promise.resolve({ data: { items: [] } }),
    ]).then(([general, perChild]) => {
      if (!alive) return
      if (general.status === 401 || perChild.status === 401) return onExpired()
      if (!general.data || !perChild.data) return setFailed(general.data ? perChild : general)
      setRows(consentRows(general.data.items, perChild.data.items))
    })
    return () => { alive = false }
  }, [guardian.token, guardian.profileId, onExpired])

  if (failed) return <p className="forest-panel-note" role="alert">{problem(failed)}</p>
  if (!rows) return <p className="forest-panel-note" role="status">불러오고 있어요.</p>
  if (!rows.length) return <p className="forest-panel-note">아직 기록이 없어요.</p>
  return (
    <ul className="report-walks is-history" aria-label="동의 기록">
      {rows.map((row, index) => (
        <li key={index}>
          <span className="report-date">{when(row.at)}</span>
          <span className="report-chip">{row.name}</span>
          <span className="report-done">{consentState(row)}</span>
        </li>
      ))}
    </ul>
  )
}

// What withdrawing does on the server (backend/app/services/consent.py withdraw_consent, privacy.py).
export function GuardianWithdraw({ guardian, onWithdrawn, onOpen, onExpired }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [done, setDone] = useState(false)
  const alive = useRef(true)
  useEffect(() => () => { alive.current = false }, [])

  async function withdraw() {
    if (busy) return
    setBusy(true)
    const result = await api.withdrawConsent(guardian.token)
    if (!alive.current) return
    setBusy(false)
    if (result.data) {
      setDone(true)
      return onWithdrawn(result.data)
    }
    if (result.status === 401) return onExpired()
    setError(problem(result))
  }

  if (done) return <p className="forest-panel-note" role="status">개인정보 동의를 철회했어요.</p>
  return (
    <>
      <p className="forest-panel-note">동의를 철회하면 이렇게 돼요.</p>
      <ul className="forest-withdraw-list">
        <li>아이의 학습 기록을 더 저장하지 않아요. 다시 동의하면 그때부터 저장해요.</li>
        <li>카메라·마이크·음성 인식 동의도 모두 꺼져요.</li>
        <li>매일 보내던 학습 리포트 메일이 멈춰요.</li>
        <li>지금까지 저장한 기록은 지워지지 않아요. 지우려면 보호자 계정의 ‘계정과 기록 삭제’를 써 주세요.</li>
      </ul>
      {error && <p className="forest-field-error" role="alert">{error}</p>}
      <button type="button" className="forest-panel-primary" disabled={busy} onClick={withdraw}>
        {busy ? '철회하고 있어요' : '동의 철회하기'}
      </button>
      <button type="button" className="forest-panel-link" onClick={() => onOpen('privacy')}>취소</button>
    </>
  )
}
