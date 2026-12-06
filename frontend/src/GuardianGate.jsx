import { useLayoutEffect, useRef, useState } from 'react'
import { checkGuardianPin, hasGuardianPin } from './guardianPin.js'

// start: 첫 방문 보호자 창 틀(.is-start, Panels.jsx). 비밀번호를 처음 정할 때는 칸 위에 따로 짧은 안내('숫자 4자리',
// '한 번 더 입력'), 칸 안은 비워 둔다(플로팅 라벨 아님). 숫자 키패드, 입력한 숫자는 ●로 가린다.
export function GuardianGate({ onUnlock, start = false }) {
  const [setup] = useState(() => {
    try { return !hasGuardianPin() } catch { return false }
  })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const mounted = useRef(false)
  useLayoutEffect(() => {
    mounted.current = true
    return () => { mounted.current = false }
  }, [])

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    const form = event.currentTarget
    const pin = form.elements.pin.value
    if (setup && pin !== form.elements.confirm.value) {
      setError('비밀번호가 서로 달라요.')
      form.elements.confirm.select()
      return
    }
    setBusy(true)
    try {
      const valid = await checkGuardianPin(pin, setup)
      if (!mounted.current) return
      if (valid) onUnlock()
      else {
        setError('비밀번호를 다시 확인해 주세요.')
        form.elements.pin.select()
      }
    } catch {
      if (mounted.current) setError('이 기기에서 비밀번호를 확인할 수 없어요.')
    } finally {
      if (mounted.current) setBusy(false)
    }
  }

  const inputProps = { type: 'password', inputMode: 'numeric', pattern: '[0-9]{4}', maxLength: 4, required: true }
  return (
    <>
      {setup && (
        <p className={'forest-panel-note' + (start ? ' forest-start-note' : '')}>
          보호자 메뉴에서 학습 기록을 보고 설정을 바꿀 수 있어요.<br />
          보호자 메뉴에 들어갈 때 이 비밀번호를 사용해요.
        </p>
      )}
      <form className={'forest-account-form' + (start ? ' forest-login-start' : '')} onSubmit={submit}>
        {setup ? <>
          <div className="forest-pin-field">
            <label htmlFor="guardian-pin">숫자 4자리</label>
            <input {...inputProps} className="forest-pin-input" id="guardian-pin" name="pin" autoComplete="new-password"
              aria-label="새 비밀번호 (숫자 4자리)" />
          </div>
          <div className="forest-pin-field">
            <label htmlFor="guardian-confirm">한 번 더 입력</label>
            <input {...inputProps} className="forest-pin-input" id="guardian-confirm" name="confirm" autoComplete="new-password"
              aria-label="비밀번호 한 번 더" />
          </div>
        </> : <>
          <label htmlFor="guardian-pin">비밀번호 (숫자 4자리)</label>
          <input {...inputProps} id="guardian-pin" name="pin" autoComplete="current-password" />
        </>}
        {/* 오류: 확인 칸 바로 아래 작은 진한 갈색 글씨 */}
        {error && <p role="alert" className="forest-field-error">{error}</p>}
        <button className="forest-panel-primary" type="submit" disabled={busy}>{setup ? '비밀번호 저장' : '열기'}</button>
      </form>
    </>
  )
}
