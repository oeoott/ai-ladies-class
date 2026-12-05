import './doodle-title.css'

const art = import.meta.env.BASE_URL + 'art/'

export function DoodleTitle() {
  return (
    <div className="doodle-title" style={{ '--doodle-leaves': `url("${art}doodle-title-leaves.png")` }}>
      <img className="doodle-title-frame" src={art + 'doodle-title-frame.png'} alt="" />
      <h1 id="entrance-title">두들</h1>
      <span className="doodle-title-leaves doodle-title-branch-left" aria-hidden="true" />
      <span className="doodle-title-leaves doodle-title-branch-right" aria-hidden="true" />
    </div>
  )
}
