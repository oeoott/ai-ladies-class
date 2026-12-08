import { useLayoutEffect, useRef } from 'react'
import { useSwapText } from './narration.js'
import { phrasesOf, sentencesOf } from './phrases.js'
import { FOOT_ROOM, FRIEND_HALF_WIDTH, FRIEND_SHARE, GROUND, MOST_FRIEND, PICTURE, REGION, STANDING, VISIBLE, dodge, drawnBox,
  fitPosition, inPolygon, nearestPlace } from './taleLayout.js'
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
      <span className="tale-block block-base" data-group="tower" />
      <span className="tale-block block-middle" data-group="tower" />
      <span className="tale-block block-cap" data-group="tower" />
      <span className="tale-beacon" data-group="tower" />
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

// Where the tale picture is drawn for an object-position (px, py: 0..1): one picture pixel is k screen pixels,
// and its top-left corner as shown (after the mirror) is at x, y in the scene. From object-fit: cover and the
// picture's transform (mirror, zoom and shift from one corner), as the browser draws it.
function frameAt(img, px, py) {
  const css = getComputedStyle(img)
  const W = img.offsetWidth, H = img.offsetHeight
  // The picture's own size once loaded (the block castle room is not 1536x1024).
  const [nw, nh] = img.naturalWidth ? [img.naturalWidth, img.naturalHeight] : PICTURE
  const s = Math.max(W / nw, H / nh)
  const ox = (W - nw * s) * px, oy = (H - nh * s) * py
  const [cx, cy] = css.transformOrigin.split(' ').map(parseFloat)
  const m = new DOMMatrix(css.transform === 'none' ? undefined : css.transform)
  const at = (x, y) => m.transformPoint(new DOMPoint(x - cx, y - cy))
  const a = at(ox, oy), b = at(ox + nw * s, oy + nh * s)
  return {
    k: Math.abs(b.x - a.x) / nw,
    x: img.offsetLeft + cx + Math.min(a.x, b.x),
    y: img.offsetTop + cy + Math.min(a.y, b.y),
  }
}
const fraction = (v) => (v.endsWith('%') ? parseFloat(v) / 100 : { left: 0, top: 0, right: 1, bottom: 1 }[v] ?? 0.5)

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
// speechTurn (lesson 3 talk): 'friend' highlights the bubble (the friend's turn), 'me' rests it (my turn).
export function TaleScene({ feeling, page, branch, ending = null, active, speech = null, speechLive = false, speechTurn, speechNoTail = null, children }) {
  // A new emotion without its own props shows the tale picture only (taleBackgrounds.js).
  const Props = scenery[feeling] || (() => null)
  const figure = useRef(null)
  // speechNoTail: 꼬리 없이 보일 글 ('라온이가 생각 중이에요'). 말풍선 글: 바뀔 때 앞 글이 0.25초 동안 사라진 뒤 새 글이 나온다 (forest-tale.css .tale-speech).
  const said = useSwapText(speech || '')
  // Place the friend and the props on the picture: again when the screen changes size or turns, when the
  // picture loads and when the scene changes (a prop moves, the card grows).
  useLayoutEffect(() => {
    const scene = figure.current?.closest('.immersive-scene')
    const img = scene?.querySelector('.tale-landscape')
    if (!scene || !img) return
    function place() {
      // 1. The picture: the page's object-position (CSS), moved as little as needed to keep this tale's region
      //    (its ground and the places the story uses) on the screen.
      img.style.removeProperty('object-position')
      const orientation = matchMedia('(orientation: portrait)').matches ? 'portrait' : 'landscape'
      const W = scene.clientWidth, H = scene.clientHeight
      const start = getComputedStyle(img).objectPosition.split(' ').map(fraction)
      const region = REGION[orientation][feeling]
      const [px, py] = region ? fitPosition((a, b) => frameAt(img, a, b), start, region, W, H) : start
      if (px !== start[0] || py !== start[1]) img.style.objectPosition = `${px * 100}% ${py * 100}%`
      const { k, x, y } = frameAt(img, px, py)

      // 2. Sizes follow the picture, but the friend is at most MOST_FRIEND times its iPad share of the height.
      const own = getComputedStyle(figure.current.querySelector('.tale-diorama'))
      const read = (css, name) => parseFloat(css.getPropertyValue(name)) || 0
      const castH = read(own, '--cast-h') || 423
      const ks = Math.min(k, (FRIEND_SHARE[orientation] * MOST_FRIEND * H) / castH)
      scene.style.setProperty('--pic-k', String(k))
      scene.style.setProperty('--pic-ks', String(ks))
      scene.style.setProperty('--pic-x', x + 'px')
      scene.style.setProperty('--pic-y', y + 'px')
      const au = (read(own, '--cast-u') || 270) + castH * FRIEND_HALF_WIDTH, av = read(own, '--cast-v') || 1000
      const at = (u, v) => [x + au * k + (u - au) * ks, y + av * k + (v - av) * ks]

      // 3. Boxes in scene px, from where each one is going (not where a move between scenes has got to). The
      //    blocks and the lamp are one tower (data-group).
      const ground = GROUND[feeling]
      // Feet: the bottom of the box as laid out (the unit keeps how far its drawn part ends above it).
      const onGround = (b) => !ground || inPolygon([((b.left + b.right) / 2 - x) / k, (b.feet - y) / k], ground)
      const onScreen = (b) => b.left >= 0 && b.right <= W && b.top >= 0 && b.bottom <= H
      const cast = figure.current.querySelector('.tale-cast')
      cast.style.removeProperty('--shift-x')
      cast.style.removeProperty('--shift-y')
      const [fl, fb] = at(read(own, '--cast-u') || 270, av)
      const animal = Object.keys(VISIBLE).find((name) => cast.querySelector('image')?.href.baseVal.includes(name))
      const castBox = { left: fl, top: fb - castH * ks, width: castH * ks * FRIEND_HALF_WIDTH * 2, height: castH * ks }
      // The friend's feet stay the bottom of its box; its drawn part is judged for overlaps.
      const units = [{ els: [cast], standing: true, friend: true, feet: fb, box: castBox, ...drawnBox(castBox, VISIBLE[animal]) }]
      const groups = new Map()
      for (const el of figure.current.querySelectorAll('.tale-props > span')) {
        el.style.removeProperty('--shift-x')
        el.style.removeProperty('--shift-y')
        const css = getComputedStyle(el)
        if (css.display === 'none' || Number(css.opacity) === 0) continue
        const h = read(css, '--h') * ks
        const w = h * (parseFloat(css.aspectRatio) || 1)
        const [x0, y0] = at(read(css, '--u'), read(css, '--v'))
        // Its drawn part, turned as CSS turns it (a fallen block, the leaves).
        const turn = css.transform === 'none' ? null : new DOMMatrix(css.transform)
        const kind = Object.keys(VISIBLE).find((name) => el.classList.contains(name))
        const { left, right, top, bottom } = drawnBox({ left: x0, top: y0 - h, width: w, height: h }, VISIBLE[kind], turn ? turn.a : 1, turn ? turn.b : 0)
        const key = el.dataset.group || el
        const g = groups.get(key) || { els: [], standing: false, left: Infinity, right: -Infinity, top: Infinity, bottom: -Infinity }
        g.els.push(el)
        g.standing ||= STANDING.some((name) => el.classList.contains(name))
        g.left = Math.min(g.left, left)
        g.right = Math.max(g.right, right)
        g.top = Math.min(g.top, top)
        g.bottom = Math.max(g.bottom, bottom)
        g.feet = Math.max(g.feet ?? -Infinity, y0)
        g.size = Math.max(g.size || 0, read(css, '--h')) // its height in the picture's own px
        groups.set(key, g)
      }
      units.push(...groups.values())
      // Grounded: standing, or set down on the ground in this scene (구름이 by the slide at the end). Wherever a
      // grounded unit has to move, its feet stay on the ground (never in the air or on the water).
      for (const unit of units) unit.grounded = unit.standing || onGround(unit)

      // 4. Safety: whatever would be off the screen, stand off the ground (on the water, the stones) or run into
      //    the top bar goes to the nearest place on the ground where it fits; the friend's speech bubble (above
      //    its head) must fit too, also clear of the card. Then the props, clear of the friend.
      const origin = scene.getBoundingClientRect()
      const local = (r) => ({ left: r.left - origin.left, right: r.right - origin.left, top: r.top - origin.top, bottom: r.bottom - origin.top })
      const covers = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom
      const bars = [...scene.querySelectorAll('.journey-progress, .scene-back, .scene-tools')].map((el) => local(el.getBoundingClientRect()))
      const paper = scene.querySelector('.edu-paper')
      // The card with a little room around it, so nothing ends up touching it.
      const room = (r, n) => ({ left: r.left - n, right: r.right + n, top: r.top - n, bottom: r.bottom + n })
      const card = paper && room(local(paper.getBoundingClientRect()), 6)
      const speech = cast.querySelector('.tale-speech')
      // The bubble's box over a friend's box b: centred on it, its tail 22px above the head (6.6% below the
      // top of the friend's laid-out box).
      const bubble = (b) => {
        const middle = (b.left + b.right) / 2, w = speech.offsetWidth
        const bottom = b.feet - (0.934 * castBox.height + 22)
        return { left: middle - w / 2, right: middle + w / 2, top: bottom - speech.offsetHeight, bottom: bottom + 18 } // with its tail
      }
      const clear = (b) => onScreen(b) && !bars.some((bar) => covers(b, bar))
      const friend = units[0]
      // Every foot at least FOOT_ROOM of the screen above its bottom (the friend's pose reaches a little below its
      // box, 3% of its height, which that room covers).
      const fits = (unit) => (b) => clear(b) && (!unit.grounded || onGround(b))
        && b.feet <= H * (1 - FOOT_ROOM)
        && (unit.friend ? !speech || (clear(bubble(b)) && !(card && covers(bubble(b), card)))
          : !covers(b, friend) && !(speech && covers(b, bubble(friend))))
      // A prop that has to move also keeps clear of the other props (where it stands it may touch one on purpose:
      // the butterfly on the flower), if such a place is near its own: within 1.4 times its height in the picture
      // or the friend's head (about 42% of the friend).
      const free = (unit, ok) => (b) => ok(b) && (unit.friend || !units.some((u) => u !== unit && !u.friend && covers(b, u)))
      const near = (unit) => 1.4 * Math.max(unit.size || 0, 0.42 * castH) * k
      const settle = (unit, ok) => {
        const [dx, dy] = (ok(unit) ? [0, 0] : nearestPlace(unit, free(unit, ok), 6, near(unit)) || nearestPlace(unit, ok)) || [0, 0]
        Object.assign(unit, { dx: (unit.dx || 0) + dx, dy: (unit.dy || 0) + dy, feet: unit.feet + dy,
          left: unit.left + dx, right: unit.right + dx, top: unit.top + dy, bottom: unit.bottom + dy })
      }
      for (const unit of units) settle(unit, fits(unit))
      // 5. A prop the card covers: a grounded one moves sideways on its ground line; a set-down one with no room
      //    there between the friend and the card (구름이 by the slide on a laptop) makes room by moving the friend
      //    a little away (with the props it would bump, along their own ground line), or else goes to the nearest
      //    ground clear of the card. A flying one (the letter, the
      //    butterfly) goes to the nearest free place. Either way where it still fits.
      const moveBy = (u, dx) => ({ ...u, left: u.left + dx, right: u.right + dx })
      const makeRoom = (unit) => {
        const dx = card.left - 8 - unit.right // just left of the card, on its own ground line
        const push = Math.min(0, unit.left + dx - 2 - friend.right)
        const there = moveBy(friend, push)
        if (!push || !fits(friend)(there)) return 0
        const bumped = units.filter((u) => u !== friend && u !== unit && covers(there, u))
        const saved = [friend, ...bumped].map((u) => [u, { ...u }])
        for (const u of [friend, ...bumped]) Object.assign(u, moveBy(u, push), { dx: (u.dx || 0) + push })
        const others = (u) => !units.some((o) => o !== u && o !== friend && o !== unit && covers(u, o))
        if (fits(unit)(moveBy(unit, dx)) && bumped.every((u) => fits(u)(u) && others(u))) return dx
        for (const [u, before] of saved) Object.assign(u, before)
        return 0
      }
      for (const unit of units.slice(1)) {
        let shift = card && unit.grounded ? dodge(unit, card, fits(unit)) : 0
        if (!shift && card && unit.grounded && !unit.standing && covers(unit, card)) shift = makeRoom(unit)
        if (shift) unit.dx = (unit.dx || 0) + shift
        else if (card && (!unit.grounded || (!unit.standing && covers(unit, card)))) settle(unit, (b) => fits(unit)(b) && !covers(b, card))
      }
      for (const unit of units.slice(1)) {
        for (const el of unit.els) {
          if (unit.dx) el.style.setProperty('--shift-x', unit.dx + 'px')
          if (unit.dy) el.style.setProperty('--shift-y', unit.dy + 'px')
        }
      }
      if (friend.dx) cast.style.setProperty('--shift-x', friend.dx + 'px')
      if (friend.dy) cast.style.setProperty('--shift-y', friend.dy + 'px')
    }
    place()
    const observer = new ResizeObserver(place)
    observer.observe(scene)
    const card = scene.querySelector('.edu-paper')
    if (card) observer.observe(card)
    img.addEventListener('load', place)
    return () => {
      observer.disconnect()
      img.removeEventListener('load', place)
      for (const name of ['--pic-k', '--pic-ks', '--pic-x', '--pic-y']) scene.style.removeProperty(name)
      img.style.removeProperty('object-position')
    }
  }, [feeling, page, branch, ending, speech])
  return (
    <figure className="edu-figure tale-figure" ref={figure}>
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
          {said.shown && (
            <p className={'tale-speech' + (speechTurn === 'me' ? ' is-rest' : '') + (said.leaving ? ' is-leaving' : '') + (speechNoTail && said.shown === speechNoTail ? ' is-no-tail' : '')}
              role={speechLive ? 'status' : undefined}>
              {/* 의미 단위로 줄 바꾸기 (감정 탐색 말풍선과 같은 규칙, phrases.js); 한 줄이 넘치면 줄 길이를 고르게 */}
              <span className="tale-speech-text" key={said.shown}>
                {(said.shown.includes('\n') ? said.shown.split('\n') : sentencesOf(said.shown).flatMap(phrasesOf)).map((phrase, index) => (
                  <span className="tale-speech-line" key={index}>{phrase}</span>
                ))}
              </span>
            </p>
          )}
        </div>
        <div className="tale-props" aria-hidden="true">
          <Props />
        </div>
      </div>
    </figure>
  )
}
