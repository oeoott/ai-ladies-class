import { GuidePortrait } from './PaintedFriend.jsx'
import { useEffect, useRef, useState } from 'react'
import { ArrowRight } from 'lucide-react'
import { FriendLook } from './FriendLook.jsx'
import { DoodleTitle } from './DoodleTitle.jsx'
import './entrance.css'

const walkDuration = 780

export function ForestEntrance({ friend, finished, resuming = false, onEnter, hidden = false,
  choosingAccount, accountEnabled, onNewAccount, onLogin }) {
  const [walking, setWalking] = useState(false)
  const [loadedWalkImage, setLoadedWalkImage] = useState(null)
  const timer = useRef(null)
  const locked = useRef(false)
  const entrance = useRef(null)

  useEffect(() => {
    locked.current = false
    setWalking(false)
    if (choosingAccount) entrance.current?.focus()
    return () => window.clearTimeout(timer.current)
  }, [hidden, choosingAccount])

  function enter() {
    if (locked.current || hidden) return
    locked.current = true
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      onEnter()
      return
    }
    setWalking(true)
    // Navigation also works when the browser suppresses CSS animation events.
    timer.current = window.setTimeout(onEnter, walkDuration)
  }

  return (
    <main
      id="main-content"
      ref={entrance}
      tabIndex={choosingAccount ? -1 : undefined}
      className={'forest-entrance' + (walking ? ' is-entering' : '') + (hidden ? ' is-in-forest' : '')}
      style={{ '--entrance-walk-duration': walkDuration + 'ms' }}
      aria-labelledby="entrance-title"
    >
      <img
        className="entrance-landscape"
        src={import.meta.env.BASE_URL + 'art/forest-gate.webp'}
        alt=""
        fetchPriority="high"
      />
      <DoodleTitle />
      <div className="entrance-clearing">
        <div
          className="entrance-walker"
          data-walk-ready={!!friend.walkImage && loadedWalkImage === friend.walkImage}
        >
          <GuidePortrait friend={friend} active={!walking && !hidden}
            className="friend-look entrance-pose-front" />
          {friend.walkImage && (
            <FriendLook
              className="entrance-pose-back"
              friend={friend}
              walking
              alt=""
              aria-hidden="true"
              onLoad={() => setLoadedWalkImage(friend.walkImage)}
            />
          )}
        </div>
      </div>
      <div className="entrance-actions" aria-label={choosingAccount ? '계정 선택' : undefined}
        role={choosingAccount ? 'group' : undefined}>
        {choosingAccount ? <>
          <button type="button" className="entrance-button" onClick={onNewAccount}>
            <span>처음이에요</span><ArrowRight aria-hidden="true" />
          </button>
          {accountEnabled && <button type="button" className="entrance-button" onClick={onLogin}>
            <span>이미 가입했어요</span><ArrowRight aria-hidden="true" />
          </button>}
        </> : <button
          type="button"
          className="entrance-button"
          aria-disabled={walking || undefined}
          onClick={enter}
        >
          <span>{resuming ? '산책 이어가기' : finished ? '오늘 학습 다시 하기' : '시작하기'}</span>
          <ArrowRight aria-hidden="true" />
        </button>}
      </div>
    </main>
  )
}
