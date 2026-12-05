import { GuidePortrait } from './PaintedFriend.jsx'
import { useEffect, useRef, useState } from 'react'
import { ArrowRight } from 'lucide-react'
import { FriendLook } from './FriendLook.jsx'
import { ReplayChoices } from './ReplayChoices.jsx'
import './entrance.css'

const walkDuration = 780

// onReplay(step, topicId): a returning child may pick one play (놀이 골라서 하기) instead of the walk.
export function ForestEntrance({ friend, finished, resuming = false, onEnter, onReplay = null, portrait, hidden = false }) {
  const [walking, setWalking] = useState(false)
  const [picking, setPicking] = useState(false)
  const [loadedWalkImage, setLoadedWalkImage] = useState(null)
  const timer = useRef(null)
  const locked = useRef(false)

  useEffect(() => {
    if (hidden) {
      locked.current = false
      setWalking(false)
    }
    return () => window.clearTimeout(timer.current)
  }, [hidden])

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
      <div className="entrance-sign">
        <span className="entrance-sign-pin left" aria-hidden="true" />
        <span className="entrance-sign-pin right" aria-hidden="true" />
        <h1 id="entrance-title">두들</h1>
      </div>
      <div className="entrance-clearing">
        {picking && onReplay && (
          <ReplayChoices portrait={portrait} onBack={() => setPicking(false)}
            onPick={(step, topicId) => { setPicking(false); onReplay(step, topicId) }} />
        )}
        <div hidden={picking && Boolean(onReplay)}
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
      <div className="entrance-actions">
        <button
          type="button"
          className="entrance-button"
          aria-disabled={walking || undefined}
          onClick={enter}
        >
          <span>{resuming ? '산책 이어가기' : finished ? '오늘 학습 다시 하기' : '시작하기'}</span>
          <ArrowRight aria-hidden="true" />
        </button>
        {onReplay && (
          <button type="button" className="entrance-button is-secondary" aria-expanded={picking}
            aria-disabled={walking || undefined} onClick={() => !walking && setPicking(!picking)}>
            <span>놀이 골라서 하기</span>
          </button>
        )}
      </div>
    </main>
  )
}
