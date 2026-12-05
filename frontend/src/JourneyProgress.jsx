import { useState } from 'react'
import { FriendLook } from './FriendLook.jsx'
import './journey.css'

export const journeyStops = ['감정 탐색', '표정 거울', '동화 놀이']
export const raonLessonStickers = ['raon-sticker-emotions.png', 'raon-sticker-mirror.png', 'raon-sticker-story.png']

export function JourneyProgress({ friend, step, completed = false }) {
  const [walking, setWalking] = useState(false)
  const [loadedPose, setLoadedPose] = useState(null)

  return (
    <div className="journey-progress" style={{ '--journey-step': step, '--journey-traveled': (step / journeyStops.length) * 100 + '%' }}>
      <ol className="journey-stops" aria-label="오늘의 산책 순서" role="list">
        {journeyStops.map((label, index) => {
          const done = index < step || (index === step && completed)
          return (
            <li
              key={label}
              className={done ? 'journey-stop is-complete' : 'journey-stop'}
              aria-current={index === step ? 'step' : undefined}
            >
              <span className="journey-stop-label">
                <span className="journey-marker" aria-hidden="true">
                  {index + 1}
                </span>
                <span className="journey-stage-name">{label}</span>
              </span>
              {done && (
                <>
                  <span className="journey-complete-sticker" aria-hidden="true">
                    {friend.id === 'lion' ? (
                      <img src={import.meta.env.BASE_URL + 'art/' + raonLessonStickers[index]} alt="" />
                    ) : (
                      <FriendLook friend={friend} alt="" />
                    )}
                  </span>
                  <span className="journey-complete-status"> 완료</span>
                </>
              )}
            </li>
          )
        })}
      </ol>
      <div
        className={'journey-walker' + (walking ? ' is-walking' : '')}
        hidden={completed}
        data-pose-ready={Boolean(friend.walkImage && loadedPose === friend.walkImage)}
        aria-hidden="true"
        onTransitionRun={() => setWalking(true)}
        onTransitionEnd={() => setWalking(false)}
        onTransitionCancel={() => setWalking(false)}
      >
        <FriendLook className="journey-standing-pose" friend={friend} />
        {friend.walkImage && (
          <FriendLook
            className="journey-walking-pose"
            friend={friend}
            walking
            onLoad={() => setLoadedPose(friend.walkImage)}
          />
        )}
      </div>
    </div>
  )
}
