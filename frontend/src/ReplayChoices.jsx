import { useContext, useId, useState } from 'react'
import { CardPortrait } from './Activities.jsx'
import { topics } from './session.js'

// 놀이 골라서 다시 하기: first a feeling (its face card from lesson 1), then one of the three plays (the trail
// pictures), as big picture cards. onPick(step, topicId). ← 뒤로 on the play step goes back to the feelings; on the
// feelings it calls onBack when given (the entrance closes the cards).
export const PLAYS = [
  { step: 0, name: '감정 탐색', picture: 'trail/cards.webp' },
  { step: 1, name: '표정 거울', picture: 'trail/mirror.webp' },
  { step: 2, name: '동화 놀이', picture: 'trail/story.webp' },
]
export const REPLAY_FEELINGS = ['joy', 'sad', 'surprise', 'anger']

export function ReplayChoices({ onPick, onBack = null, portrait }) {
  const cardPortrait = useContext(CardPortrait)
  const id = useId()
  const [topicId, setTopicId] = useState(null)
  const feelings = REPLAY_FEELINGS.map((feeling) => topics.find((t) => t.id === feeling)).filter(Boolean)
  const prefix = (portrait || cardPortrait) === 'girl' ? 'girl-' : ''
  const back = topicId ? () => setTopicId(null) : onBack
  const cards = topicId
    ? PLAYS.map((play) => ({ key: play.step, name: play.name, picture: play.picture, pick: () => onPick(play.step, topicId) }))
    : feelings.map((t) => ({ key: t.id, name: t.label, picture: 'art/cards/' + prefix + t.id + '.webp', pick: () => setTopicId(t.id) }))
  return (
    <section className="replay-choices" aria-labelledby={id}>
      <div className="replay-head">
        {back && (
          <button type="button" className="replay-back" onClick={back}>
            <span aria-hidden="true">←</span> 뒤로
          </button>
        )}
        <h2 id={id}>{topicId ? '한 번 더 하고 싶은 놀이' : '한 번 더 만나고 싶은 마음'}</h2>
      </div>
      <ul role="list" data-step={topicId ? 'play' : 'feeling'}>
        {cards.map((card) => (
          <li key={card.key}>
            <button type="button" className="replay-card" onClick={card.pick}>
              <img src={import.meta.env.BASE_URL + card.picture} alt="" />
              <span>{card.name}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
