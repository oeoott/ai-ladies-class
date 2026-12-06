import { GuidePortrait } from './PaintedFriend.jsx'
import { useEffect, useRef, useState } from 'react'
import { ArrowRight } from 'lucide-react'
import { FriendLook } from './FriendLook.jsx'
import './entrance.css'

const walkDuration = 780

export function ForestEntrance({ friend, finished, resuming = false, onEnter, hidden = false }) {
  const [walking, setWalking] = useState(false)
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
        <h1 id="entrance-title">
          {/* 제목 그림 (public/art/title.png, 1536×1024, 글자 둘레에 여백이 있다). 읽기 도구는 alt '두들'을 읽는다. */}
          <img className="entrance-title-image" src={import.meta.env.BASE_URL + 'art/title.png'} alt="두들" />
        </h1>
      </div>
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
      <div className="entrance-actions">
        <button
          type="button"
          className="entrance-button"
          aria-disabled={walking || undefined}
          onClick={enter}
        >
          <span>{resuming ? '산책 이어가기' : finished ? '오늘 학습 다시 하기' : '시작하기'}</span>
          <ArrowRight strokeWidth={2.5} aria-hidden="true" />
        </button>
      </div>
    </main>
  )
}
