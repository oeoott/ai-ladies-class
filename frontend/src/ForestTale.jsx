import './forest-tale.css'

export function TaleActions({ actions, onChoose }) {
  return (
    <div className="edu-choices" role="group" aria-label="이야기 속에서 할 행동">
      {actions.map(({ label }, index) => (
        <button key={label} type="button" className="edu-reply tale-action" onClick={() => onChoose(index)}>
          {label}
        </button>
      ))}
    </div>
  )
}

function PostOffice() {
  return (
    <>
      <span className="tale-postbox" />
      <span className="tale-plane" />
    </>
  )
}

function Lighthouse() {
  return (
    <>
      <span className="tale-mat" />
      <span className="tale-block block-base" />
      <span className="tale-block block-middle" />
      <span className="tale-block block-cap" />
      <span className="tale-beacon" />
    </>
  )
}

function ButterflyGarden() {
  return (
    <>
      <span className="tale-leaf" />
      <span className="tale-rocks" />
      <span className="tale-flower" />
      <span className="tale-butterfly" />
    </>
  )
}

function CloudPlayground() {
  return (
    <>
      <span className="tale-cloud-friend" />
      <span className="tale-turn first-leaf">1</span>
      <span className="tale-turn next-leaf">2</span>
    </>
  )
}

const scenery = {
  joy: PostOffice,
  sad: Lighthouse,
  surprise: ButterflyGarden,
  anger: CloudPlayground,
}

// The story marks a child's choice with a lasting change to a pictured object.
// The same outcome is described in the story text.
// speech: what the friend says in this scene (an action's result line, the friend's reply), shown in a
// speech bubble above the friend's head (inside the friend's box, so it goes where the friend stands) instead
// of in the card. speechLive announces it (a new reply).
// ending: the '조금 더' choice of the ending scene (its sentence places a prop, e.g. 화남 구름이), else null.
export function TaleScene({ feeling, page, branch, ending = null, active, speech = null, speechLive = false, children }) {
  // A new emotion without its own props shows the tale picture only (taleBackgrounds.js).
  const Props = scenery[feeling] || (() => null)
  return (
    <figure className="edu-figure tale-figure">
      <div
        className="tale-diorama"
        data-world={feeling}
        data-page={page + 1}
        data-outcome={branch ?? undefined}
        data-ending={ending ?? undefined}
        data-paused={!active || undefined}
      >
        <div className="tale-cast">
          {children}
          {speech && <p className="tale-speech" role={speechLive ? 'status' : undefined}>{speech}</p>}
        </div>
        <div className="tale-props" aria-hidden="true">
          <Props />
        </div>
      </div>
    </figure>
  )
}
